"""Zero-dependency native Windows WASAPI audio capture (Desktop Loopback + Microphone) via ctypes."""

from __future__ import annotations

import ctypes
import struct
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from PySide6.QtMultimedia import QMediaDevices

COINIT_MULTITHREADED = 0x0
CLSCTX_ALL = 0x17
E_RENDER = 0
E_CAPTURE = 1
E_CONSOLE = 0
AUDCLNT_SHAREMODE_SHARED = 0
AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_BUFFERFLAGS_SILENT = 0x2
WAVE_FORMAT_PCM = 1
WAVE_FORMAT_IEEE_FLOAT = 3
WAVE_FORMAT_EXTENSIBLE = 0xFFFE


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, s: str) -> "_GUID":
        s = s.strip("{}").replace("-", "")
        d1 = int(s[0:8], 16)
        d2 = int(s[8:12], 16)
        d3 = int(s[12:16], 16)
        d4 = (ctypes.c_ubyte * 8)(*[int(s[16 + i * 2 : 18 + i * 2], 16) for i in range(8)])
        return cls(d1, d2, d3, d4)


CLSID_MMDeviceEnumerator = _GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
IID_IMMDeviceEnumerator = _GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
IID_IAudioClient = _GUID.from_str("{1CB9AD4C-DBFA-4c32-B178-C2F568A703B2}")
IID_IAudioCaptureClient = _GUID.from_str("{C8ADBD64-E71E-48a0-A4DE-185C395CD317}")
KSDATAFORMAT_SUBTYPE_IEEE_FLOAT = _GUID.from_str("{00000003-0000-0010-8000-00aa00389b71}")


class _WAVEFORMATEX(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("wFormatTag", ctypes.c_uint16),
        ("nChannels", ctypes.c_uint16),
        ("nSamplesPerSec", ctypes.c_uint32),
        ("nAvgBytesPerSec", ctypes.c_uint32),
        ("nBlockAlign", ctypes.c_uint16),
        ("wBitsPerSample", ctypes.c_uint16),
        ("cbSize", ctypes.c_uint16),
    ]


class _WAVEFORMATEXTENSIBLE(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("Format", _WAVEFORMATEX),
        ("wValidBitsPerSample", ctypes.c_uint16),
        ("dwChannelMask", ctypes.c_uint32),
        ("SubFormat", _GUID),
    ]


_MIC_CACHE: list[tuple[str, str]] = []
_MIC_CACHE_TS: float = 0.0


def list_microphones(force_refresh: bool = False) -> list[tuple[str, str]]:
    """Return [(device_id, display_name), ...] starting with 'default' (cached briefly to speed up startup)."""
    global _MIC_CACHE, _MIC_CACHE_TS
    now = time.monotonic()
    if not force_refresh and _MIC_CACHE and (now - _MIC_CACHE_TS) < 6.0:
        return list(_MIC_CACHE)

    default_desc = ""
    try:
        default_dev = QMediaDevices.defaultAudioInput()
        if not default_dev.isNull():
            default_desc = default_dev.description().strip()
    except Exception:
        pass

    default_label = (
        f"Системный по умолчанию ({default_desc})" if default_desc else "Системный по умолчанию"
    )
    items: list[tuple[str, str]] = [("default", default_label)]

    try:
        for dev in QMediaDevices.audioInputs():
            dev_id = bytes(dev.id()).decode("utf-8", errors="replace").strip()
            desc = dev.description().strip()
            if dev_id and desc:
                items.append((dev_id, desc))
    except Exception:
        pass
    _MIC_CACHE = list(items)
    _MIC_CACHE_TS = now
    return items


def get_microphone_label(device_id: str) -> str:
    """Return human-readable name for a saved microphone device_id."""
    mics = list_microphones()
    for did, name in mics:
        if did == device_id:
            return name
    return mics[0][1] if mics else "Системный по умолчанию"


def _vtable(ptr: ctypes.c_void_p) -> ctypes.POINTER(ctypes.c_void_p):
    return ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]


def _com_call(ptr: ctypes.c_void_p, idx: int, restype, argtypes, *args):
    fn_type = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    fn = fn_type(_vtable(ptr)[idx])
    return fn(ptr, *args)


def _release(ptr: Optional[ctypes.c_void_p]) -> None:
    if ptr and ptr.value:
        try:
            _com_call(ptr, 2, ctypes.c_ulong, ())
        except Exception:
            pass


def _make_wav_header(
    data_size: int,
    channels: int,
    sample_rate: int,
    bits_per_sample: int,
    is_float: bool,
) -> bytes:
    """Build standard 44-byte RIFF/WAVE header (PCM or IEEE Float) readable natively by FFmpeg."""
    fmt_tag = WAVE_FORMAT_IEEE_FLOAT if is_float else WAVE_FORMAT_PCM
    block_align = channels * (bits_per_sample // 8)
    byte_rate = sample_rate * block_align
    riff_size = 36 + data_size
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        riff_size,
        b"WAVE",
        b"fmt ",
        16,
        fmt_tag,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )


class WasapiStreamRecorder:
    """Captures a Windows WASAPI audio stream (system loopback or microphone) into a WAV file.

    Pads silent intervals against a shared monotonic start clock so loopback tracks stay in lip-sync
    even when desktop audio is silent for parts of the recording.
    """

    def __init__(
        self,
        out_wav: Path,
        loopback: bool = False,
        device_id: str = "default",
    ) -> None:
        self.out_wav = Path(out_wav)
        self.loopback = loopback
        self.device_id = device_id or "default"
        self.error: str = ""
        self.frames_written: int = 0

        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._start_t: float = 0.0

    def start(self, shared_start_t: Optional[float] = None) -> bool:
        """Start capture thread and wait briefly for WASAPI initialization. Returns True if ready."""
        if sys.platform != "win32":
            self.error = "WASAPI доступен только на Windows."
            return False
        self._start_t = shared_start_t if shared_start_t is not None else time.monotonic()
        self._stop_event.clear()
        self._ready_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready_event.wait(timeout=2.5)
        return not bool(self.error)

    def stop(self) -> bool:
        """Stop capture, finalize WAV header, and return True if a valid non-empty WAV was written."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=3.0)
            self._thread = None
        return self.out_wav.is_file() and self.out_wav.stat().st_size > 44

    def _run(self) -> None:
        ole32 = ctypes.windll.ole32
        co_hr = ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        co_inited = co_hr in (0, 1)

        enum_ptr = ctypes.c_void_p()
        dev_ptr = ctypes.c_void_p()
        client_ptr = ctypes.c_void_p()
        cap_ptr = ctypes.c_void_p()
        pwfx = ctypes.POINTER(_WAVEFORMATEX)()
        started_client = False

        try:
            hr = ole32.CoCreateInstance(
                ctypes.byref(CLSID_MMDeviceEnumerator),
                None,
                CLSCTX_ALL,
                ctypes.byref(IID_IMMDeviceEnumerator),
                ctypes.byref(enum_ptr),
            )
            if hr != 0:
                self.error = f"WASAPI enumerator error ({hex(hr & 0xFFFFFFFF)})"
                return

            # Pick specific endpoint ID if provided, else default console endpoint
            got_dev = False
            if not self.loopback and self.device_id and self.device_id != "default":
                # IMMDeviceEnumerator::GetDevice = vtable index 5
                hr_id = _com_call(
                    enum_ptr,
                    5,
                    ctypes.c_long,
                    (ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_void_p)),
                    self.device_id,
                    ctypes.byref(dev_ptr),
                )
                got_dev = hr_id == 0 and bool(dev_ptr.value)

            if not got_dev:
                flow = E_RENDER if self.loopback else E_CAPTURE
                # IMMDeviceEnumerator::GetDefaultAudioEndpoint = vtable index 4
                hr = _com_call(
                    enum_ptr,
                    4,
                    ctypes.c_long,
                    (ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)),
                    flow,
                    E_CONSOLE,
                    ctypes.byref(dev_ptr),
                )
                if hr != 0 or not dev_ptr.value:
                    self.error = "Не найдено аудиоустройство Windows."
                    return

            # IMMDevice::Activate = vtable index 3
            hr = _com_call(
                dev_ptr,
                3,
                ctypes.c_long,
                (ctypes.POINTER(_GUID), ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)),
                ctypes.byref(IID_IAudioClient),
                CLSCTX_ALL,
                None,
                ctypes.byref(client_ptr),
            )
            if hr != 0:
                self.error = f"IAudioClient Activate error ({hex(hr & 0xFFFFFFFF)})"
                return

            # IAudioClient::GetMixFormat = vtable index 8
            hr = _com_call(
                client_ptr,
                8,
                ctypes.c_long,
                (ctypes.POINTER(ctypes.POINTER(_WAVEFORMATEX)),),
                ctypes.byref(pwfx),
            )
            if hr != 0 or not pwfx:
                self.error = f"GetMixFormat error ({hex(hr & 0xFFFFFFFF)})"
                return

            wf = pwfx.contents
            channels = int(wf.nChannels)
            sample_rate = int(wf.nSamplesPerSec)
            bits = int(wf.wBitsPerSample)
            block_align = int(wf.nBlockAlign)
            is_float = wf.wFormatTag == WAVE_FORMAT_IEEE_FLOAT
            if wf.wFormatTag == WAVE_FORMAT_EXTENSIBLE:
                ext = ctypes.cast(pwfx, ctypes.POINTER(_WAVEFORMATEXTENSIBLE)).contents
                is_float = bytes(ext.SubFormat) == bytes(KSDATAFORMAT_SUBTYPE_IEEE_FLOAT)

            flags = AUDCLNT_STREAMFLAGS_LOOPBACK if self.loopback else 0
            # IAudioClient::Initialize = vtable index 3
            hr = _com_call(
                client_ptr,
                3,
                ctypes.c_long,
                (ctypes.c_int, ctypes.c_uint32, ctypes.c_int64, ctypes.c_int64, ctypes.c_void_p, ctypes.c_void_p),
                AUDCLNT_SHAREMODE_SHARED,
                flags,
                10_000_000,  # 1s buffer
                0,
                pwfx,
                None,
            )
            if hr != 0:
                self.error = f"IAudioClient Initialize error ({hex(hr & 0xFFFFFFFF)})"
                return

            # IAudioClient::GetService = vtable index 14
            hr = _com_call(
                client_ptr,
                14,
                ctypes.c_long,
                (ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)),
                ctypes.byref(IID_IAudioCaptureClient),
                ctypes.byref(cap_ptr),
            )
            if hr != 0:
                self.error = f"IAudioCaptureClient error ({hex(hr & 0xFFFFFFFF)})"
                return

            # IAudioClient::Start = vtable index 10
            hr = _com_call(client_ptr, 10, ctypes.c_long, ())
            if hr != 0:
                self.error = f"IAudioClient Start error ({hex(hr & 0xFFFFFFFF)})"
                return
            started_client = True

            self.out_wav.parent.mkdir(parents=True, exist_ok=True)
            data_bytes = 0
            frames_written = 0

            with open(self.out_wav, "wb") as fp:
                # Reserve 44-byte WAV header
                fp.write(_make_wav_header(0, channels, sample_rate, bits, is_float))
                self._ready_event.set()

                last_packet_t = time.monotonic()
                while not self._stop_event.is_set():
                    pkt = ctypes.c_uint32(0)
                    hr_pkt = _com_call(
                        cap_ptr,
                        5,
                        ctypes.c_long,
                        (ctypes.POINTER(ctypes.c_uint32),),
                        ctypes.byref(pkt),
                    )
                    if hr_pkt != 0:
                        break

                    got_any = False
                    while pkt.value > 0:
                        got_any = True
                        data_p = ctypes.c_void_p()
                        n_frames = ctypes.c_uint32(0)
                        b_flags = ctypes.c_uint32(0)
                        hr_buf = _com_call(
                            cap_ptr,
                            3,
                            ctypes.c_long,
                            (
                                ctypes.POINTER(ctypes.c_void_p),
                                ctypes.POINTER(ctypes.c_uint32),
                                ctypes.POINTER(ctypes.c_uint32),
                                ctypes.c_void_p,
                                ctypes.c_void_p,
                            ),
                            ctypes.byref(data_p),
                            ctypes.byref(n_frames),
                            ctypes.byref(b_flags),
                            None,
                            None,
                        )
                        if hr_buf == 0 and n_frames.value > 0:
                            # If loopback had a silent gap before this real packet, pad silence to stay synced
                            now_t = time.monotonic()
                            expected = int((now_t - self._start_t) * sample_rate)
                            gap = expected - (frames_written + int(n_frames.value))
                            if gap > int(sample_rate * 0.06):
                                pad_bytes = gap * block_align
                                fp.write(b"\x00" * pad_bytes)
                                data_bytes += pad_bytes
                                frames_written += gap

                            byte_len = int(n_frames.value) * block_align
                            if (b_flags.value & AUDCLNT_BUFFERFLAGS_SILENT) or not data_p.value:
                                fp.write(b"\x00" * byte_len)
                            else:
                                fp.write(ctypes.string_at(data_p.value, byte_len))
                            data_bytes += byte_len
                            frames_written += int(n_frames.value)
                            last_packet_t = now_t

                            _com_call(cap_ptr, 4, ctypes.c_long, (ctypes.c_uint32,), n_frames.value)
                        else:
                            break

                        _com_call(
                            cap_ptr,
                            5,
                            ctypes.c_long,
                            (ctypes.POINTER(ctypes.c_uint32),),
                            ctypes.byref(pkt),
                        )

                    if not got_any:
                        # On silent desktop loopback, periodically pad zero frames so track matches video length
                        now_t = time.monotonic()
                        if self.loopback and (now_t - last_packet_t) > 0.08:
                            expected = int((now_t - self._start_t) * sample_rate)
                            gap = expected - frames_written
                            if gap > 0:
                                pad_bytes = gap * block_align
                                fp.write(b"\x00" * pad_bytes)
                                data_bytes += pad_bytes
                                frames_written += gap
                                last_packet_t = now_t
                        self._stop_event.wait(timeout=0.012)

                # Pad final tail to exact stop timestamp if loopback was silent at end
                if self.loopback:
                    expected = int((time.monotonic() - self._start_t) * sample_rate)
                    gap = expected - frames_written
                    if gap > 0:
                        pad_bytes = gap * block_align
                        fp.write(b"\x00" * pad_bytes)
                        data_bytes += pad_bytes
                        frames_written += gap

                fp.seek(0)
                fp.write(_make_wav_header(data_bytes, channels, sample_rate, bits, is_float))
                self.frames_written = frames_written
        except Exception as exc:
            self.error = f"Ошибка записи звука: {exc}"
        finally:
            self._ready_event.set()
            if started_client:
                try:
                    _com_call(client_ptr, 11, ctypes.c_long, ())
                except Exception:
                    pass
            if pwfx:
                try:
                    ole32.CoTaskMemFree(pwfx)
                except Exception:
                    pass
            _release(cap_ptr)
            _release(client_ptr)
            _release(dev_ptr)
            _release(enum_ptr)
            if co_inited:
                try:
                    ole32.CoUninitialize()
                except Exception:
                    pass
