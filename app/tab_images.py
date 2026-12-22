"""Batch Image Converter & Optimizer tab (PNG / JPG / WebP / multi-res ICO, resize, EXIF strip)."""

from __future__ import annotations

import struct
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt, QThread, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QImage, QImageReader, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .config import (
    IMAGE_EXTENSIONS,
    WORKSPACE_SUBDIRS,
    AppSettings,
    make_unique_path,
    open_in_explorer,
    safe_is_dir,
    safe_is_file,
    save_settings,
)
from .icons import SkeuoIconLabel, bind_icon, get_icon
from .media_library import MediaItem, MediaLibraryService, format_file_size
from .styles import CollapsibleSection, FlowLayout, SegmentedControl, make_card, make_divider
from .toast import show_toast

RESIZE_OPTIONS: list[tuple[int, str]] = [
    (0, "Без изменения"),
    (1920, "До 1920 px (Full HD)"),
    (1280, "До 1280 px (HD / Web)"),
    (800, "До 800 px (Компакт)"),
    (512, "До 512 px (Аватар / Стикер)"),
    (256, "До 256 px (Иконка)"),
]


def write_multi_res_ico(src_img: QImage, dest: Path) -> None:
    """Write a crisp multi-resolution Windows .ico (16..256 px) with PNG frames and centered aspect."""
    sizes = [16, 24, 32, 48, 64, 128, 256]
    blobs: list[tuple[int, bytes]] = []
    for sz in sizes:
        canvas = QImage(sz, sz, QImage.Format.Format_ARGB32_Premultiplied)
        canvas.fill(Qt.GlobalColor.transparent)
        scaled = src_img.scaled(
            sz,
            sz,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        p = QPainter(canvas)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawImage((sz - scaled.width()) // 2, (sz - scaled.height()) // 2, scaled)
        p.end()

        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        canvas.save(buf, "PNG")
        blobs.append((sz, bytes(buf.data())))
        buf.close()

    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries = []
    chunks = []
    for sz, blob in blobs:
        w = 0 if sz >= 256 else sz
        h = 0 if sz >= 256 else sz
        entries.append(struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(blob), offset))
        chunks.append(blob)
        offset += len(blob)
    dest.write_bytes(header + b"".join(entries) + b"".join(chunks))


def convert_single_image(
    src_path: Path,
    out_dir: Path,
    target_format: str,
    quality: int = 85,
    max_side: int = 0,
) -> tuple[Path, int, int]:
    """Convert/compress/resize a single image and strip EXIF via QImage re-encoding."""
    src_bytes = src_path.stat().st_size
    reader = QImageReader(str(src_path))
    reader.setAutoTransform(True)
    img = reader.read()
    if img.isNull():
        raise ValueError(reader.errorString() or "Не удалось прочитать изображение")

    if max_side > 0 and max(img.width(), img.height()) > max_side:
        img = img.scaled(
            max_side,
            max_side,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    fmt = target_format.lower().lstrip(".")
    ext = ".jpg" if fmt in ("jpg", "jpeg") else f".{fmt}"
    out_path = make_unique_path(out_dir / f"{src_path.stem}{ext}")

    if fmt == "ico":
        write_multi_res_ico(img, out_path)
    elif fmt in ("jpg", "jpeg"):
        if img.hasAlphaChannel():
            flat = QImage(img.size(), QImage.Format.Format_RGB32)
            flat.fill(QColor("#ffffff"))
            p = QPainter(flat)
            p.drawImage(0, 0, img)
            p.end()
            img = flat
        if not img.save(str(out_path), "JPG", max(40, min(100, quality))):
            raise OSError("Не удалось сохранить JPG")
    elif fmt == "webp":
        if not img.save(str(out_path), "WEBP", max(40, min(100, quality))):
            raise OSError("Не удалось сохранить WebP")
    else:
        if not img.save(str(out_path), "PNG", -1):
            raise OSError("Не удалось сохранить PNG")

    out_bytes = out_path.stat().st_size
    return out_path, src_bytes, out_bytes


class ImageConvertWorker(QThread):
    """Background batch image converter/compressor worker."""

    file_started = Signal(int, str)
    file_finished = Signal(int, str, str, str)  # idx, state("done"|"error"|"cancelled"), message, out_path
    overall_progress = Signal(int, str)
    batch_finished = Signal(int, int, bool, int, int, str, str)  # ok, err, cancelled, tot_in, tot_out, last_file, last_dir

    def __init__(
        self,
        files: list[str],
        target_format: str,
        quality: int,
        max_side: int,
        use_source_dir: bool,
        custom_dir: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.files = list(files)
        self.target_format = target_format
        self.quality = quality
        self.max_side = max_side
        self.use_source_dir = use_source_dir
        self.custom_dir = custom_dir
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        total = len(self.files)
        ok_n = 0
        err_n = 0
        tot_in = 0
        tot_out = 0
        last_file = ""
        last_dir = ""

        for idx, fp_str in enumerate(self.files):
            if self._cancel_event.is_set():
                self.file_finished.emit(idx, "cancelled", "Отменено", "")
                continue
            src = Path(fp_str)
            self.file_started.emit(idx, src.name)
            self.overall_progress.emit(int((idx / max(1, total)) * 100), f"Файл {idx + 1} из {total}: {src.name}")

            if not src.is_file():
                err_n += 1
                self.file_finished.emit(idx, "error", "Файл не найден", "")
                continue

            out_dir = src.parent if self.use_source_dir else Path(self.custom_dir)
            try:
                out_p, sb, ob = convert_single_image(
                    src_path=src,
                    out_dir=out_dir,
                    target_format=self.target_format,
                    quality=self.quality,
                    max_side=self.max_side,
                )
                ok_n += 1
                tot_in += sb
                tot_out += ob
                last_file = str(out_p)
                last_dir = str(out_p.parent)
                if sb > 0:
                    diff = int(round((1.0 - ob / sb) * 100))
                    delta = f"−{diff}%" if diff >= 0 else f"+{abs(diff)}%"
                    status = f"✓ {format_file_size(ob)} ({delta})"
                else:
                    status = f"✓ {format_file_size(ob)}"
                self.file_finished.emit(idx, "done", status, str(out_p))
            except Exception as exc:
                err_n += 1
                self.file_finished.emit(idx, "error", f"Ошибка: {exc}", "")

            self.overall_progress.emit(
                int(((idx + 1) / max(1, total)) * 100),
                f"Обработано {idx + 1} из {total}",
            )

        self.batch_finished.emit(
            ok_n,
            err_n,
            self._cancel_event.is_set(),
            tot_in,
            tot_out,
            last_file,
            last_dir,
        )


class _ImageDropZone(QFrame):
    """Drag-and-drop / click area for adding one or more images."""

    files_dropped = Signal(list)
    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(94)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(14)

        lay.addWidget(SkeuoIconLabel("images", 52))

        tv = QVBoxLayout()
        tv.setSpacing(3)
        title = QLabel("Перетащите изображения сюда или нажмите для выбора")
        title.setObjectName("DropTitle")
        tv.addWidget(title)

        sub = QLabel(
            "PNG, JPG, WebP, BMP, TIFF, GIF → пакетная конвертация в WebP / JPG / PNG / ICO (16..256), ресайз и очистка EXIF"
        )
        sub.setObjectName("MutedLabel")
        sub.setWordWrap(True)
        tv.addWidget(sub)
        lay.addLayout(tv, stretch=1)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for u in event.mimeData().urls():
                if Path(u.toLocalFile()).suffix.lower() in IMAGE_EXTENSIONS:
                    self.setProperty("dragActive", True)
                    self.style().unpolish(self)
                    self.style().polish(self)
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragLeaveEvent(self, _event) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragActive", False)
        self.style().unpolish(self)
        self.style().polish(self)
        found: list[str] = []
        for u in event.mimeData().urls():
            p = Path(u.toLocalFile())
            if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS:
                found.append(str(p))
        if found:
            self.files_dropped.emit(found)
            event.acceptProposedAction()


class ImageConverterTab(QWidget):
    """Batch Image Converter & Compressor synced with Screenshots library."""

    open_settings_requested = Signal(str)
    media_created = Signal(str, str)  # category ("img"), file_path
    activity_logged = Signal(str, str, str, str, object)

    def __init__(
        self,
        settings: AppSettings,
        media_library: Optional[MediaLibraryService] = None,
        parent: Optional[QWidget] = None,
        defer_library: bool = False,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.media_library = media_library
        self._files: list[str] = []
        self._lib_items: list[MediaItem] = []
        self._worker: Optional[ImageConvertWorker] = None
        self._last_result_file: str = ""
        self._last_result_dir: str = ""
        self._loading = False
        self._auto_expanded_lib = False

        self._build_ui()
        self.sync_from_settings()
        if not defer_library:
            self.refresh_library_suggestions()
        self._update_controls()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(18, 16, 18, 18)
        root.setSpacing(12)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # 1. Drop zone
        self.drop_zone = _ImageDropZone()
        self.drop_zone.clicked.connect(self._browse_files)
        self.drop_zone.files_dropped.connect(self._add_files)
        root.addWidget(self.drop_zone)

        # 2. Cross-tool Screenshots library picker
        self.lib_section = CollapsibleSection("Скриншоты из библиотеки PrismTools (0)", expanded=False)
        lib_top = QHBoxLayout()
        lib_top.setSpacing(8)
        hint = QLabel("Добавляйте сохранённые скриншоты в очередь оптимизации в один клик:")
        hint.setObjectName("MutedLabel")
        lib_top.addWidget(hint, stretch=1)

        self.lib_add_all_btn = QPushButton("Добавить все")
        bind_icon(self.lib_add_all_btn, "add_all", 17, variant="action")
        self.lib_add_all_btn.setObjectName("SoftSmallButton")
        self.lib_add_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lib_add_all_btn.clicked.connect(self._add_all_library)
        lib_top.addWidget(self.lib_add_all_btn)

        self.lib_refresh_btn = QPushButton()
        self.lib_refresh_btn.setObjectName("SmallButton")
        self.lib_refresh_btn.setFixedSize(34, 30)
        bind_icon(self.lib_refresh_btn, "refresh", 20)
        self.lib_refresh_btn.setToolTip("Обновить список скриншотов")
        self.lib_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lib_refresh_btn.clicked.connect(self.refresh_library_suggestions)
        lib_top.addWidget(self.lib_refresh_btn)
        self.lib_section.content_layout.addLayout(lib_top)

        self.lib_scroll = QScrollArea()
        self.lib_scroll.setWidgetResizable(True)
        self.lib_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.lib_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lib_scroll.setMaximumHeight(150)

        self.lib_host = QWidget()
        self.lib_host.setStyleSheet("background: transparent;")
        self.lib_layout = QVBoxLayout(self.lib_host)
        self.lib_layout.setContentsMargins(0, 0, 0, 0)
        self.lib_layout.setSpacing(6)
        self.lib_scroll.setWidget(self.lib_host)
        self.lib_section.content_layout.addWidget(self.lib_scroll)
        root.addWidget(self.lib_section)

        # 3. Queue header + table
        qh = QHBoxLayout()
        self.count_lbl = QLabel("Очередь изображений (0)")
        self.count_lbl.setObjectName("SectionTitle")
        qh.addWidget(self.count_lbl)
        qh.addStretch()

        self.add_btn = QPushButton("Добавить файлы…")
        bind_icon(self.add_btn, "add_files", 17, variant="action")
        self.add_btn.setObjectName("SmallButton")
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self._browse_files)
        qh.addWidget(self.add_btn)

        self.clear_btn = QPushButton("Очистить список")
        bind_icon(self.clear_btn, "clear", 17, variant="action")
        self.clear_btn.setObjectName("SmallButton")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self._clear_files)
        qh.addWidget(self.clear_btn)
        root.addLayout(qh)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ФАЙЛ", "ИСХОДНЫЙ", "СТАТУС", ""])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setMinimumHeight(104)
        self.table.setMaximumHeight(148)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 96)
        self.table.setColumnWidth(2, 175)
        self.table.setColumnWidth(3, 42)
        root.addWidget(self.table)

        # 4. Conversion options card
        opts_card = make_card()
        oc = QVBoxLayout(opts_card)
        oc.setContentsMargins(16, 14, 16, 14)
        oc.setSpacing(11)

        r1 = FlowLayout(h_spacing=10, v_spacing=8)

        fmt_grp = QWidget()
        fg = QHBoxLayout(fmt_grp)
        fg.setContentsMargins(0, 0, 0, 0)
        fg.setSpacing(8)
        fl = QLabel("Формат:")
        fl.setObjectName("SectionTitle")
        fg.addWidget(fl)
        self.fmt_seg = SegmentedControl(
            [
                ("webp", "WebP"),
                ("jpg", "JPG"),
                ("png", "PNG"),
                ("ico", "ICO (16..256)"),
            ]
        )
        self.fmt_seg.changed.connect(self._on_options_changed)
        fg.addWidget(self.fmt_seg)
        r1.addWidget(fmt_grp)

        qual_grp = QWidget()
        qg = QHBoxLayout(qual_grp)
        qg.setContentsMargins(0, 0, 0, 0)
        qg.setSpacing(8)
        self.qual_lbl = QLabel("Качество: 85%")
        self.qual_lbl.setObjectName("SectionTitle")
        self.qual_lbl.setMinimumWidth(104)
        qg.addWidget(self.qual_lbl)
        self.qual_slider = QSlider(Qt.Orientation.Horizontal)
        self.qual_slider.setRange(40, 100)
        self.qual_slider.setValue(85)
        self.qual_slider.setFixedWidth(135)
        self.qual_slider.valueChanged.connect(self._on_quality_changed)
        qg.addWidget(self.qual_slider)
        r1.addWidget(qual_grp)
        oc.addLayout(r1)

        r2 = FlowLayout(h_spacing=10, v_spacing=8)
        sz_grp = QWidget()
        sg = QHBoxLayout(sz_grp)
        sg.setContentsMargins(0, 0, 0, 0)
        sg.setSpacing(8)
        rl = QLabel("Размер:")
        rl.setObjectName("SectionTitle")
        sg.addWidget(rl)
        self.resize_combo = QComboBox()
        self.resize_combo.setMinimumWidth(195)
        for px, title in RESIZE_OPTIONS:
            self.resize_combo.addItem(title, px)
        sg.addWidget(self.resize_combo)
        r2.addWidget(sz_grp)

        self.exif_cb = QCheckBox("Очистить EXIF-метаданные (камера, GPS)")
        self.exif_cb.setChecked(True)
        self.exif_cb.toggled.connect(self._on_options_changed)
        r2.addWidget(self.exif_cb)
        oc.addLayout(r2)

        oc.addWidget(make_divider())

        r3 = QHBoxLayout()
        r3.setSpacing(8)
        r3.addWidget(SkeuoIconLabel("folder", 24))
        self.folder_pill = QLabel("")
        self.folder_pill.setObjectName("TagNeutral")
        r3.addWidget(self.folder_pill)
        r3.addStretch()

        self.settings_btn = QPushButton(" Папка сохранения")
        self.settings_btn.setObjectName("GhostButton")
        bind_icon(self.settings_btn, "settings", 22)
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(lambda: self.open_settings_requested.emit("images"))
        r3.addWidget(self.settings_btn)
        oc.addLayout(r3)
        root.addWidget(opts_card)

        # 5. Progress card
        prog_card = make_card()
        pc = QVBoxLayout(prog_card)
        pc.setContentsMargins(15, 11, 15, 12)
        pc.setSpacing(8)

        sr = QHBoxLayout()
        self.status_lbl = QLabel("Добавьте изображения или выберите скриншоты из библиотеки выше.")
        self.status_lbl.setObjectName("BannerNormal")
        self.status_lbl.setWordWrap(True)
        sr.addWidget(self.status_lbl, stretch=1)

        self.pct_lbl = QLabel("0%")
        self.pct_lbl.setObjectName("PercentLabel")
        sr.addWidget(self.pct_lbl)
        pc.addLayout(sr)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        pc.addWidget(self.progress)
        root.addWidget(prog_card)

        # 6. Action buttons
        act = QHBoxLayout()
        act.setSpacing(8)

        self.convert_btn = QPushButton(" Конвертировать")
        self.convert_btn.setObjectName("PrimaryButton")
        bind_icon(self.convert_btn, "images", 20, variant="on_accent")
        self.convert_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.convert_btn.clicked.connect(self._start_conversion)
        act.addWidget(self.convert_btn)

        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_work)
        act.addWidget(self.cancel_btn)

        act.addStretch()

        self.open_folder_btn = QPushButton(" Открыть папку")
        bind_icon(self.open_folder_btn, "folder", 22)
        self.open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_btn.clicked.connect(self._open_result_folder)
        act.addWidget(self.open_folder_btn)
        root.addLayout(act)
        root.addStretch(1)

    # ---------- Settings & Library ----------
    def sync_from_settings(self) -> None:
        self._loading = True
        try:
            self.fmt_seg.set_value(self.settings.img_format, emit=False)
            self.qual_slider.setValue(self.settings.img_quality)
            self.qual_lbl.setText(f"Качество: {self.settings.img_quality}%")
            self.exif_cb.setChecked(self.settings.img_strip_exif)
        finally:
            self._loading = False
        self._sync_quality_visibility()

        mode = self.settings.img_output_mode
        if mode == "source":
            self.folder_pill.setText("Папка исходного файла")
            self.folder_pill.setToolTip("Сохраняется рядом с исходной картинкой")
        elif mode == "workspace":
            self.folder_pill.setText(f"Общая (\\{WORKSPACE_SUBDIRS['img']})")
            self.folder_pill.setToolTip(self.settings.get_images_dir())
        else:
            raw = self.settings.get_images_dir()
            short = raw if len(raw) <= 38 else ("…" + raw[-37:])
            self.folder_pill.setText(short)
            self.folder_pill.setToolTip(raw)

    def _sync_quality_visibility(self) -> None:
        fmt = self.fmt_seg.value()
        uses_q = fmt in ("webp", "jpg")
        self.qual_lbl.setVisible(uses_q)
        self.qual_slider.setVisible(uses_q)
        self.resize_combo.setEnabled(fmt != "ico" and not self.is_busy())

    def _on_quality_changed(self, val: int) -> None:
        self.qual_lbl.setText(f"Качество: {val}%")
        self._on_options_changed()

    def _on_options_changed(self, *_args) -> None:
        self._sync_quality_visibility()
        if self._loading:
            return
        self.settings.img_format = self.fmt_seg.value()
        self.settings.img_quality = self.qual_slider.value()
        self.settings.img_strip_exif = self.exif_cb.isChecked()
        save_settings(self.settings)

    def refresh_library_suggestions(self) -> None:
        self._lib_items = self.media_library.list_images_for_converter(limit=20) if self.media_library else []
        n = len(self._lib_items)
        self.lib_section._title = f"Скриншоты из библиотеки PrismTools ({n})"
        self.lib_section.set_expanded(self.lib_section.is_expanded())
        if n > 0 and not self._auto_expanded_lib:
            self._auto_expanded_lib = True
            self.lib_section.set_expanded(True)

        while self.lib_layout.count():
            child = self.lib_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        queued = {str(Path(p).resolve()).lower() for p in self._files}
        self.lib_add_all_btn.setEnabled(bool(self._lib_items) and not self.is_busy())

        if not self._lib_items:
            empty = QLabel("Сохранённых скриншотов пока нет. Сохраните скриншот — он сразу появится здесь.")
            empty.setObjectName("MutedLabel")
            empty.setWordWrap(True)
            empty.setContentsMargins(6, 6, 6, 6)
            self.lib_layout.addWidget(empty)
            self.lib_scroll.setFixedHeight(42)
            return

        for item in self._lib_items:
            row = QFrame()
            row.setObjectName("Card")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 6, 10, 6)
            rl.setSpacing(8)
            rl.addWidget(SkeuoIconLabel("shots", 26))

            nm = QLabel(item.name)
            nm.setObjectName("SectionTitle")
            nm.setToolTip(str(item.path))
            rl.addWidget(nm, stretch=1)

            sz = QLabel(format_file_size(item.size_bytes))
            sz.setObjectName("MutedLabel")
            rl.addWidget(sz)

            already = str(item.path.resolve()).lower() in queued
            btn = QPushButton("В очереди" if already else "+ Добавить")
            btn.setObjectName("SmallButton" if already else "SoftSmallButton")
            btn.setEnabled(not already and not self.is_busy())
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, p=str(item.path): self._add_files([p]))
            rl.addWidget(btn)
            self.lib_layout.addWidget(row)

        self.lib_scroll.setFixedHeight(min(150, max(54, len(self._lib_items) * 48)))

    # ---------- Queue Management ----------
    def _browse_files(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(IMAGE_EXTENSIONS))
        start = self.settings.get_shots_dir()
        if not safe_is_dir(start):
            start = self.settings.workspace_root
        chosen, _ = QFileDialog.getOpenFileNames(
            self,
            "Выберите изображения",
            start,
            f"Изображения ({exts});;Все файлы (*.*)",
        )
        if chosen:
            self._add_files(chosen)

    def _add_all_library(self) -> None:
        self._add_files([str(item.path) for item in self._lib_items])

    def _add_files(self, paths: list[str]) -> None:
        existing = {str(Path(p).resolve()).lower() for p in self._files}
        for raw in paths:
            p = Path(raw)
            if not safe_is_file(p) or p.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            key = str(p.resolve()).lower()
            if key in existing:
                continue
            existing.add(key)
            self._files.append(str(p))
            row = self.table.rowCount()
            self.table.insertRow(row)

            it_name = QTableWidgetItem(p.name)
            it_name.setToolTip(str(p))
            self.table.setItem(row, 0, it_name)
            self.table.setItem(row, 1, QTableWidgetItem(format_file_size(p.stat().st_size)))
            self.table.setItem(row, 2, QTableWidgetItem("Ожидание"))

            rm_btn = QPushButton("✕")
            rm_btn.setObjectName("SmallButton")
            rm_btn.setFixedSize(28, 24)
            rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rm_btn.clicked.connect(lambda _c=False, fp=str(p): self._remove_file(fp))
            self.table.setCellWidget(row, 3, rm_btn)
            self.table.setRowHeight(row, 34)

        self.count_lbl.setText(f"Очередь изображений ({len(self._files)})")
        self.refresh_library_suggestions()
        self._update_controls()

    def _remove_file(self, file_path: str) -> None:
        if self.is_busy():
            return
        try:
            idx = self._files.index(file_path)
        except ValueError:
            return
        self._files.pop(idx)
        self.table.removeRow(idx)
        self.count_lbl.setText(f"Очередь изображений ({len(self._files)})")
        self.refresh_library_suggestions()
        self._update_controls()

    def _clear_files(self) -> None:
        if self.is_busy():
            return
        self._files.clear()
        self.table.setRowCount(0)
        self.count_lbl.setText("Очередь изображений (0)")
        self.progress.setValue(0)
        self.pct_lbl.setText("0%")
        self.refresh_library_suggestions()
        self._update_controls()

    # ---------- Batch Conversion ----------
    def _start_conversion(self) -> None:
        if not self._files or self.is_busy():
            return
        for row in range(self.table.rowCount()):
            self.table.setItem(row, 2, QTableWidgetItem("Ожидание"))
        self.progress.setValue(0)
        self.pct_lbl.setText("0%")
        self._set_banner("Запуск пакетной обработки изображений…", "normal")

        worker = ImageConvertWorker(
            files=self._files,
            target_format=self.fmt_seg.value(),
            quality=self.qual_slider.value(),
            max_side=0 if self.fmt_seg.value() == "ico" else int(self.resize_combo.currentData() or 0),
            use_source_dir=self.settings.img_output_mode == "source",
            custom_dir=self.settings.get_images_dir(),
            parent=self,
        )
        worker.file_started.connect(self._on_file_started)
        worker.file_finished.connect(self._on_file_finished)
        worker.overall_progress.connect(self._on_progress)
        worker.batch_finished.connect(self._on_batch_finished)
        worker.finished.connect(self._on_thread_done)
        self._worker = worker
        self._update_controls()
        worker.start()

    def _on_file_started(self, idx: int, _name: str) -> None:
        if 0 <= idx < self.table.rowCount():
            self.table.setItem(idx, 2, QTableWidgetItem("Конвертация…"))

    def _on_file_finished(self, idx: int, state: str, msg: str, out_path: str) -> None:
        if 0 <= idx < self.table.rowCount():
            self.table.setItem(idx, 2, QTableWidgetItem(msg))
        if state == "done" and out_path:
            self.media_created.emit("img", out_path)

    def _on_progress(self, pct: int, text: str) -> None:
        self.progress.setValue(pct)
        self.pct_lbl.setText(f"{pct}%")
        self._set_banner(text, "normal")

    def _on_batch_finished(
        self,
        ok_n: int,
        err_n: int,
        cancelled: bool,
        tot_in: int,
        tot_out: int,
        last_file: str,
        last_dir: str,
    ) -> None:
        if last_file:
            self._last_result_file = last_file
        if last_dir:
            self._last_result_dir = last_dir

        if cancelled:
            self._set_banner(f"Отменено. Успешно обработано: {ok_n}.", "warning")
            show_toast("Конвертация изображений отменена", kind="warning", duration_ms=2600)
        elif ok_n > 0 and err_n == 0:
            if tot_in > 0 and tot_out > 0:
                diff = int(round((1.0 - tot_out / tot_in) * 100))
                delta = f"−{diff}%" if diff >= 0 else f"+{abs(diff)}%"
                msg = (
                    f"✓ Готово! Файлов: {ok_n}  ·  {format_file_size(tot_in)} → "
                    f"{format_file_size(tot_out)} ({delta})"
                )
            else:
                msg = f"✓ Готово! Обработано файлов: {ok_n}."
            self._set_banner(msg, "success")
            fmt_up = self.fmt_seg.value().upper()
            reveal_cb = (
                (lambda fp=last_file: open_in_explorer(fp, select_file=True))
                if last_file
                else (lambda fd=last_dir: open_in_explorer(fd))
            )
            self.activity_logged.emit(
                "images",
                f"Конвертация {ok_n} шт. → {fmt_up}",
                "Изображения",
                format_file_size(tot_out),
                reveal_cb if last_file else None,
            )
            show_toast(
                f"Изображения готовы ({fmt_up})",
                msg.lstrip("✓ ").strip(),
                kind="success",
                action_label="В папку",
                on_action=reveal_cb,
            )
        elif ok_n > 0:
            self._set_banner(f"Завершено с ошибками: успешно {ok_n}, ошибок {err_n}.", "warning")
            show_toast(
                "Конвертация завершена с ошибками",
                f"Успешно: {ok_n}, ошибок: {err_n}",
                kind="warning",
            )
        else:
            self._set_banner(f"Не удалось обработать файлы (ошибок: {err_n}).", "error")
            show_toast("Ошибка конвертации изображений", f"Не удалось обработать файлы ({err_n}).", kind="error")

    def _on_thread_done(self) -> None:
        self._worker = None
        self._update_controls()

    def _set_banner(self, text: str, kind: str = "normal") -> None:
        mapping = {
            "normal": "BannerNormal",
            "success": "BannerSuccess",
            "error": "BannerError",
            "warning": "BannerWarning",
        }
        self.status_lbl.setText(text)
        self.status_lbl.setObjectName(mapping.get(kind, "BannerNormal"))
        self.status_lbl.style().unpolish(self.status_lbl)
        self.status_lbl.style().polish(self.status_lbl)

    def _update_controls(self) -> None:
        busy = self.is_busy()
        has_files = bool(self._files)
        self.convert_btn.setEnabled(has_files and not busy)
        self.cancel_btn.setEnabled(busy)
        self.add_btn.setEnabled(not busy)
        self.clear_btn.setEnabled(has_files and not busy)
        self.fmt_seg.setEnabled(not busy)
        self.qual_slider.setEnabled(not busy)
        self.exif_cb.setEnabled(not busy)
        self._sync_quality_visibility()

    def _open_result_folder(self) -> None:
        if self._last_result_file and safe_is_file(self._last_result_file):
            open_in_explorer(self._last_result_file, select_file=True)
            return
        folder = Path(self._last_result_dir or self.settings.get_images_dir())
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        if safe_is_dir(folder):
            open_in_explorer(folder)

    def is_busy(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def cancel_work(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()

    def wait_for_stop(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(4000)

    def apply_theme(self, theme_name: str, accent_name: str) -> None:
        self.lib_refresh_btn.setIcon(get_icon("refresh", 20, theme_name, accent_name))
