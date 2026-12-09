import json
import os
import re
import sys
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
import urllib.error
import urllib.parse
import urllib.request
import winsound

import mss
import numpy as np
import pytesseract
from PIL import Image, ImageEnhance


def get_base_dir() -> str:
    """実行ファイル（exe）またはスクリプト配置ディレクトリを返す"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")


DEFAULT_CONFIG = {
    "tesseract": {
        "tesseract_cmd": r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        "lang": "jpn",
        "psm": 7,
        "oem": 3,
    },
    "voicevox": {
        "base_url": "http://127.0.0.1:50021",
        "speaker_id": 3,
        "speed_scale": 1.1,
        "timeout": 15.0,
    },
    "image_processing": {
        "contrast": 1.35,
        "padding": 2,
        "scale_factor": 2.0,
        "remove_ruby": True,
        "ruby_height_ratio": 0.55,
    },
    "hotkeys": {
        "enabled": True,
        "line1": "F1",
        "line2": "F2",
        "center": "F3",
        "both": "F4",
        "stop": "Escape",
    },
    "active_preset": "デフォルト",
    "presets": {
        "デフォルト": {
            "line1": {"left": 200, "top": 780, "width": 1520, "height": 85},
            "line2": {"left": 200, "top": 870, "width": 1520, "height": 85},
            "center": {"left": 300, "top": 420, "width": 1320, "height": 180},
        }
    },
}


class VoicevoxSpeaker:
    """
    VOICEVOX Engine API でWAV音声を生成し、winsound で再生・停止するラッパー
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:50021",
        speaker_id: int = 3,
        speed_scale: float = 1.1,
        timeout: float = 15.0,
    ):
        self.base_url = (base_url or "http://127.0.0.1:50021").rstrip("/")
        self.speaker_id = int(speaker_id)
        self.speed_scale = float(speed_scale)
        self.timeout = float(timeout)
        self._stop_event = threading.Event()
        self._play_lock = threading.Lock()

    def update_settings(
        self,
        base_url: str,
        speaker_id: int,
        speed_scale: float = 1.1,
        timeout: float = 15.0,
    ):
        self.base_url = (base_url or "http://127.0.0.1:50021").rstrip("/")
        self.speaker_id = int(speaker_id)
        self.speed_scale = float(speed_scale)
        self.timeout = float(timeout)

    def _synthesize_wav_bytes(self, text: str) -> bytes:
        """VOICEVOX Engine にリクエストして WAV バイト列を取得する"""
        query_params = urllib.parse.urlencode(
            {"text": text, "speaker": self.speaker_id}
        )
        query_url = f"{self.base_url}/audio_query?{query_params}"

        req_query = urllib.request.Request(query_url, method="POST")
        try:
            with urllib.request.urlopen(req_query, timeout=self.timeout) as resp:
                query_data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as e:
            raise RuntimeError(
                f"VOICEVOX Engine に接続できませんでした（{self.base_url}）。\n"
                f"VOICEVOX が起動しているか確認してください。\n詳細: {e}"
            )

        query_data["speedScale"] = self.speed_scale

        synth_url = (
            f"{self.base_url}/synthesis?speaker={urllib.parse.quote(str(self.speaker_id))}"
        )
        body_bytes = json.dumps(query_data, ensure_ascii=False).encode("utf-8")
        req_synth = urllib.request.Request(
            synth_url,
            data=body_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req_synth, timeout=self.timeout) as resp:
                return resp.read()
        except urllib.error.URLError as e:
            raise RuntimeError(f"VOICEVOX 音声合成に失敗しました。\n詳細: {e}")

    def _play_wav_bytes(self, wav_bytes: bytes):
        """メモリ上の WAV バイト列を winsound で再生する"""
        if self._stop_event.is_set() or not wav_bytes:
            return
        winsound.PlaySound(wav_bytes, winsound.SND_MEMORY | winsound.SND_NODEFAULT)

    def speak(self, text: str):
        text = (text or "").strip()
        if not text:
            return

        with self._play_lock:
            self._stop_event.clear()
            wav_bytes = self._synthesize_wav_bytes(text)
            if self._stop_event.is_set() or not wav_bytes:
                return
            self._play_wav_bytes(wav_bytes)

    def stop(self):
        self._stop_event.set()
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass


class RegionSelectorOverlay(tk.Toplevel):
    """全画面半透明オーバーレイでドラッグ範囲指定を行うウィンドウ"""

    def __init__(self, parent, title_text: str, initial_rect: dict, on_complete):
        super().__init__(parent)
        self.on_complete = on_complete
        self.start_x = None
        self.start_y = None
        self.rect_id = None

        self.attributes("-fullscreen", True)
        self.attributes("-alpha", 0.30)
        self.attributes("-topmost", True)
        self.configure(bg="black", cursor="crosshair")

        self.canvas = tk.Canvas(self, highlightthickness=0, bg="black", cursor="crosshair")
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.canvas.create_text(
            30,
            30,
            anchor="nw",
            fill="#00FF88",
            font=("Meiryo UI", 14, "bold"),
            text=f"【{title_text}】ドラッグで範囲を指定してください（Esc / 右クリックでキャンセル）",
        )

        if initial_rect:
            x1 = initial_rect["left"]
            y1 = initial_rect["top"]
            x2 = x1 + initial_rect["width"]
            y2 = y1 + initial_rect["height"]
            self.canvas.create_rectangle(
                x1, y1, x2, y2, outline="#FFD700", width=2, dash=(6, 4)
            )

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<ButtonPress-3>", lambda e: self.destroy())
        self.bind("<Escape>", lambda e: self.destroy())

    def _on_press(self, event):
        self.start_x = event.x_root
        self.start_y = event.y_root
        if self.rect_id:
            self.canvas.delete(self.rect_id)
        self.rect_id = self.canvas.create_rectangle(
            self.start_x, self.start_y, self.start_x, self.start_y,
            outline="#00FFFF", width=3, fill="#00FFFF", stipple="gray25"
        )

    def _on_drag(self, event):
        if self.start_x is None or self.start_y is None:
            return
        self.canvas.coords(self.rect_id, self.start_x, self.start_y, event.x_root, event.y_root)

    def _on_release(self, event):
        if self.start_x is None or self.start_y is None:
            return
        end_x = event.x_root
        end_y = event.y_root

        left = int(min(self.start_x, end_x))
        top = int(min(self.start_y, end_y))
        width = int(abs(end_x - self.start_x))
        height = int(abs(end_y - self.start_y))

        self.destroy()
        if width >= 10 and height >= 10:
            self.on_complete({"left": left, "top": top, "width": width, "height": height})
        else:
            messagebox.showwarning("範囲が小さすぎます", "幅・高さともに10px以上で指定してください。")


class GameTextOCRApp:
    NORMAL_GEOMETRY = "820x780"
    COMPACT_GEOMETRY = "230x270"

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("ゲームテキスト OCR 読み上げツール (VOICEVOX)")
        self.root.geometry(self.NORMAL_GEOMETRY)
        self.root.minsize(200, 220)

        self.config = self._load_config()
        self._apply_tesseract_config()

        vv_cfg = self.config.get("voicevox", {})
        self.speaker = VoicevoxSpeaker(
            base_url=vv_cfg.get("base_url", "http://127.0.0.1:50021"),
            speaker_id=vv_cfg.get("speaker_id", 3),
            speed_scale=vv_cfg.get("speed_scale", 1.1),
            timeout=vv_cfg.get("timeout", 15.0),
        )

        self.region_vars = {
            "line1": {k: tk.StringVar() for k in ("left", "top", "width", "height")},
            "line2": {k: tk.StringVar() for k in ("left", "top", "width", "height")},
            "center": {k: tk.StringVar() for k in ("left", "top", "width", "height")},
        }

        img_cfg = self.config.get("image_processing", {})
        self.contrast_var = tk.DoubleVar(value=img_cfg.get("contrast", 1.35))
        self.padding_var = tk.IntVar(value=img_cfg.get("padding", 2))
        self.remove_ruby_var = tk.BooleanVar(value=img_cfg.get("remove_ruby", True))
        self.ruby_ratio_var = tk.DoubleVar(value=img_cfg.get("ruby_height_ratio", 0.55))

        self.speaker_id_var = tk.IntVar(value=int(vv_cfg.get("speaker_id", 3)))
        self.preset_var = tk.StringVar(value=self.config.get("active_preset", "デフォルト"))
        self.status_var = tk.StringVar(value="準備完了")

        # 縮小モード状態（True: 読み上げ・モード切替のみの画面）
        self.compact_mode_var = tk.BooleanVar(value=False)
        self.mode_toggle_text_var = tk.StringVar(value="縮小モード")

        self.main_frame = None
        self.compact_frame = None
        self.full_sections = []

        self._build_ui()
        self._load_active_preset_to_vars()
        self._bind_hotkeys()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _load_config(self) -> dict:
        if not os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
            return json.loads(json.dumps(DEFAULT_CONFIG))

        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            loaded = json.load(f)

        merged = json.loads(json.dumps(DEFAULT_CONFIG))
        for section, vals in loaded.items():
            if isinstance(vals, dict) and section in merged and section != "presets":
                merged[section].update(vals)
            else:
                merged[section] = vals
        if not merged.get("presets"):
            merged["presets"] = json.loads(json.dumps(DEFAULT_CONFIG["presets"]))
        if merged.get("active_preset") not in merged["presets"]:
            merged["active_preset"] = next(iter(merged["presets"].keys()))
        return merged

    def _save_config(self):
        self.config.setdefault("voicevox", {})["speaker_id"] = int(self.speaker_id_var.get())
        self.config["image_processing"]["contrast"] = round(float(self.contrast_var.get()), 2)
        self.config["image_processing"]["padding"] = int(self.padding_var.get())
        self.config["image_processing"]["remove_ruby"] = bool(self.remove_ruby_var.get())
        self.config["image_processing"]["ruby_height_ratio"] = round(float(self.ruby_ratio_var.get()), 2)
        self.config["active_preset"] = self.preset_var.get()

        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)

    def _apply_tesseract_config(self):
        tess_cfg = self.config.get("tesseract", {})
        cmd = tess_cfg.get("tesseract_cmd", "")
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd

    def _apply_voicevox_config(self):
        vv_cfg = self.config.get("voicevox", {})
        self.speaker.update_settings(
            base_url=vv_cfg.get("base_url", "http://127.0.0.1:50021"),
            speaker_id=int(self.speaker_id_var.get()),
            speed_scale=vv_cfg.get("speed_scale", 1.1),
            timeout=vv_cfg.get("timeout", 15.0),
        )

    def _is_window_topmost_active(self) -> bool:
        """自ウィンドウが現在アクティブ（最前面でフォーカス保持中）かを判定する"""
        try:
            if self.root.state() in ("iconic", "withdrawn"):
                return False
            return self.root.focus_displayof() is not None
        except Exception:
            return False

    def _bind_hotkeys(self):
        """config.json の hotkeys 設定に基づき、ウィンドウ最前面時のキー操作を登録する"""
        hk_cfg = self.config.get("hotkeys", {})
        if not hk_cfg.get("enabled", True):
            return

        action_map = {
            "line1": lambda: self._run_read_mode("line1"),
            "line2": lambda: self._run_read_mode("line2"),
            "center": lambda: self._run_read_mode("center"),
            "both": lambda: self._run_read_mode("both"),
            "stop": self._stop_speaking,
        }

        for action_key, callback in action_map.items():
            key_name = str(hk_cfg.get(action_key, "")).strip()
            if not key_name:
                continue
            tk_seq = self._to_tk_key_sequence(key_name)
            if not tk_seq:
                continue

            def _handler(event, cb=callback):
                if self._is_window_topmost_active():
                    cb()
                    return "break"
                return None

            try:
                self.root.bind_all(tk_seq, _handler)
            except tk.TclError:
                pass

    @staticmethod
    def _to_tk_key_sequence(key_name: str) -> str:
        """設定文字列（例: 'F1', 'Escape', 'Space', 'a'）を Tkinter キーイベント表記へ変換する"""
        k = key_name.strip()
        if not k:
            return ""
        lower = k.lower()
        specials = {
            "esc": "<Escape>",
            "escape": "<Escape>",
            "space": "<space>",
            "enter": "<Return>",
            "return": "<Return>",
            "tab": "<Tab>",
        }
        if lower in specials:
            return specials[lower]
        if re.fullmatch(r"f([1-9]|1[0-2])", lower):
            return f"<{lower.upper()}>"
        if len(k) == 1:
            return f"<Key-{k}>"
        if k.startswith("<") and k.endswith(">"):
            return k
        return f"<{k}>"

    def _get_current_regions_from_ui(self) -> dict:
        result = {}
        for key in ("line1", "line2", "center"):
            rect = {}
            for dim in ("left", "top", "width", "height"):
                raw = self.region_vars[key][dim].get().strip()
                rect[dim] = int(float(raw))
            if rect["width"] <= 0 or rect["height"] <= 0:
                raise ValueError(f"{key} の幅・高さは1以上の整数を指定してください。")
            result[key] = rect
        return result

    def _set_regions_to_ui(self, regions: dict):
        for key in ("line1", "line2", "center"):
            rect = regions.get(key, DEFAULT_CONFIG["presets"]["デフォルト"][key])
            for dim in ("left", "top", "width", "height"):
                self.region_vars[key][dim].set(str(rect.get(dim, 0)))

    def _load_active_preset_to_vars(self):
        preset_name = self.preset_var.get()
        presets = self.config.get("presets", {})
        if preset_name in presets:
            self._set_regions_to_ui(presets[preset_name])
            self.status_var.set(f"プリセット「{preset_name}」を読み込みました")

    def _save_current_as_preset(self):
        try:
            regions = self._get_current_regions_from_ui()
        except ValueError as e:
            messagebox.showerror("入力エラー", str(e))
            return

        current_name = self.preset_var.get()
        name = simpledialog.askstring(
            "プリセット保存",
            "保存するプリセット名を入力してください（既存名を指定すると上書き）:",
            initialvalue=current_name,
            parent=self.root,
        )
        if not name:
            return
        name = name.strip()
        if not name:
            return

        self.config.setdefault("presets", {})[name] = regions
        self.preset_var.set(name)
        self.preset_combo["values"] = list(self.config["presets"].keys())
        self._save_config()
        self.status_var.set(f"プリセット「{name}」を保存しました")
        messagebox.showinfo("保存完了", f"プリセット「{name}」を config.json に保存しました。")

    def _delete_preset(self):
        presets = self.config.get("presets", {})
        name = self.preset_var.get()
        if len(presets) <= 1:
            messagebox.showwarning("削除不可", "最低1つのプリセットを残す必要があります。")
            return
        if name not in presets:
            return
        if not messagebox.askyesno("確認", f"プリセット「{name}」を削除しますか？"):
            return

        del presets[name]
        next_name = next(iter(presets.keys()))
        self.preset_var.set(next_name)
        self.preset_combo["values"] = list(presets.keys())
        self._load_active_preset_to_vars()
        self._save_config()
        self.status_var.set(f"プリセット「{name}」を削除しました")

    def _open_overlay_selector(self, region_key: str, label_jp: str):
        try:
            current_rect = {
                dim: int(float(self.region_vars[region_key][dim].get() or 0))
                for dim in ("left", "top", "width", "height")
            }
        except ValueError:
            current_rect = None

        self.root.iconify()
        self.root.after(
            180,
            lambda: RegionSelectorOverlay(
                self.root,
                title_text=label_jp,
                initial_rect=current_rect,
                on_complete=lambda rect: self._on_region_selected(region_key, label_jp, rect),
            ),
        )

    def _on_region_selected(self, region_key: str, label_jp: str, rect: dict):
        self.root.deiconify()
        for dim in ("left", "top", "width", "height"):
            self.region_vars[region_key][dim].set(str(rect[dim]))
        self.status_var.set(
            f"{label_jp}を設定: X={rect['left']}, Y={rect['top']}, W={rect['width']}, H={rect['height']}"
        )

    def _capture_region(self, rect: dict) -> Image.Image:
        monitor = {
            "left": int(rect["left"]),
            "top": int(rect["top"]),
            "width": int(rect["width"]),
            "height": int(rect["height"]),
        }
        with mss.mss() as sct:
            shot = sct.grab(monitor)
            return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def _extract_foreground_components(self, gray_img: Image.Image):
        """
        グレースケール画像から前景の連結成分を抽出する。
        戻り値: (arr, bg_val, components)
        """
        arr = np.array(gray_img, dtype=np.uint8)
        if arr.size == 0:
            return arr, 128.0, []

        h_img, w_img = arr.shape
        border_pixels = np.concatenate([
            arr[0, :],
            arr[-1, :],
            arr[:, 0],
            arr[:, -1],
        ]).astype(np.float32)
        bg_val = float(np.median(border_pixels))
        bg_is_dark = bg_val < 128.0

        hist, _ = np.histogram(arr.ravel(), bins=256, range=(0, 256))
        total = arr.size
        sum_total = np.dot(np.arange(256), hist)
        sum_b = 0.0
        w_b = 0.0
        max_var = -1.0
        otsu_thresh = 128
        for t in range(256):
            w_b += hist[t]
            if w_b == 0:
                continue
            w_f = total - w_b
            if w_f == 0:
                break
            sum_b += t * hist[t]
            m_b = sum_b / w_b
            m_f = (sum_total - sum_b) / w_f
            var_between = w_b * w_f * (m_b - m_f) ** 2
            if var_between > max_var:
                max_var = var_between
                otsu_thresh = t

        if bg_is_dark:
            fg = (arr > otsu_thresh).astype(np.uint8)
        else:
            fg = (arr < otsu_thresh).astype(np.uint8)

        visited = np.zeros((h_img, w_img), dtype=bool)
        components = []

        for y in range(h_img):
            row_fg = fg[y]
            for x in range(w_img):
                if row_fg[x] and not visited[y, x]:
                    stack = [(x, y)]
                    visited[y, x] = True
                    x0 = x1 = x
                    y0 = y1 = y
                    area = 0
                    while stack:
                        cx, cy = stack.pop()
                        area += 1
                        if cx < x0:
                            x0 = cx
                        elif cx > x1:
                            x1 = cx
                        if cy < y0:
                            y0 = cy
                        elif cy > y1:
                            y1 = cy

                        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                            if 0 <= nx < w_img and 0 <= ny < h_img:
                                if not visited[ny, nx] and fg[ny, nx]:
                                    visited[ny, nx] = True
                                    stack.append((nx, ny))

                    bw = x1 - x0 + 1
                    bh = y1 - y0 + 1
                    if bh >= 4 and bw >= 3 and area >= 8:
                        components.append((x0, y0, x1, y1, bw, bh, area))

        return arr, bg_val, components

    def _remove_ruby_from_image(self, gray_img: Image.Image) -> Image.Image:
        """
        ゲームテキスト特有のルビ（ふりがな）を画像レベルで除去する。
        連結成分の高さが本文文字の高さ基準より小さい文字塊を背景色で塗りつぶす。
        """
        arr, bg_val, components = self._extract_foreground_components(gray_img)
        if len(components) < 2:
            return gray_img

        heights = np.array([c[5] for c in components], dtype=np.float32)
        main_char_h = float(np.percentile(heights, 75))
        if main_char_h <= 0:
            return gray_img

        ratio = float(self.ruby_ratio_var.get())
        ruby_height_limit = main_char_h * ratio

        cleaned_arr = arr.copy()
        fill_val = int(round(bg_val))

        for x0, y0, x1, y1, bw, bh, area in components:
            if bh < ruby_height_limit:
                cleaned_arr[y0 : y1 + 1, x0 : x1 + 1] = fill_val

        return Image.fromarray(cleaned_arr, mode="L")

    def _trim_margins(self, gray_img: Image.Image, padding: int = 2) -> Image.Image:
        """
        テキスト文字以外の外枠・線・装飾ノイズを除外し、
        文字本体が収まる最小領域へ切り詰めて指定パディングのみ残す。
        """
        arr, _, components = self._extract_foreground_components(gray_img)
        if not components:
            return gray_img

        h_img, w_img = arr.shape

        char_components = []
        for c in components:
            x0, y0, x1, y1, bw, bh, area = c
            touches_border = (x0 <= 1 or y0 <= 1 or x1 >= w_img - 2 or y1 >= h_img - 2)
            is_long_line = (bw > w_img * 0.65 and bh <= max(8, h_img * 0.2)) or (
                bh > h_img * 0.85 and bw <= max(8, w_img * 0.2)
            )
            if touches_border and is_long_line:
                continue
            char_components.append(c)

        target_comps = char_components if char_components else components

        x_min = min(c[0] for c in target_comps)
        y_min = min(c[1] for c in target_comps)
        x_max = max(c[2] for c in target_comps) + 1
        y_max = max(c[3] for c in target_comps) + 1

        pad = max(0, int(padding))
        crop_x0 = max(0, x_min - pad)
        crop_y0 = max(0, y_min - pad)
        crop_x1 = min(gray_img.width, x_max + pad)
        crop_y1 = min(gray_img.height, y_max + pad)

        if crop_x1 <= crop_x0 or crop_y1 <= crop_y0:
            return gray_img

        return gray_img.crop((crop_x0, crop_y0, crop_x1, crop_y1))

    def _preprocess_image(self, pil_img: Image.Image) -> Image.Image:
        """グレースケール・コントラスト調整 → ルビ除去 → 文字領域への余白除去 → 拡大"""
        contrast = float(self.contrast_var.get())
        padding = int(self.padding_var.get())
        scale_factor = float(self.config.get("image_processing", {}).get("scale_factor", 2.0))

        gray = pil_img.convert("L")
        if abs(contrast - 1.0) > 1e-3:
            gray = ImageEnhance.Contrast(gray).enhance(contrast)

        if self.remove_ruby_var.get():
            gray = self._remove_ruby_from_image(gray)

        trimmed = self._trim_margins(gray, padding=padding)

        if scale_factor > 1.0:
            new_w = max(1, int(trimmed.width * scale_factor))
            new_h = max(1, int(trimmed.height * scale_factor))
            trimmed = trimmed.resize((new_w, new_h), Image.Resampling.LANCZOS)

        return trimmed

    def _clean_recognized_text(self, text: str) -> str:
        """OCR出力の不要な空白や記号ノイズを整形"""
        if not text:
            return ""
        text = re.sub(r"(?<=[^\x00-\x7F])\s+(?=[^\x00-\x7F])", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def _ocr_single_region(self, rect: dict) -> str:
        raw_img = self._capture_region(rect)
        proc_img = self._preprocess_image(raw_img)

        tess_cfg = self.config.get("tesseract", {})
        lang = tess_cfg.get("lang", "jpn")
        psm = int(tess_cfg.get("psm", 7))
        oem = int(tess_cfg.get("oem", 3))
        custom_config = f"--oem {oem} --psm {psm}"

        text = pytesseract.image_to_string(proc_img, lang=lang, config=custom_config)
        return self._clean_recognized_text(text)

    def _run_read_mode(self, mode: str):
        try:
            regions = self._get_current_regions_from_ui()
        except ValueError as e:
            messagebox.showerror("範囲設定エラー", str(e))
            return

        self._apply_tesseract_config()
        self._apply_voicevox_config()
        self._save_config()

        def worker():
            try:
                self.root.after(0, lambda: self.status_var.set("OCR抽出中..."))

                if mode == "both":
                    t1 = self._ocr_single_region(regions["line1"])
                    t2 = self._ocr_single_region(regions["line2"])
                    parts = [p for p in (t1, t2) if p]
                    combined = "。".join(parts) if parts else ""
                    display_text = f"[1行目] {t1}\n[2行目] {t2}\n---\n[結合] {combined}"
                    speak_text = combined
                else:
                    label_map = {"line1": "1行目", "line2": "2行目", "center": "中央"}
                    t = self._ocr_single_region(regions[mode])
                    display_text = f"[{label_map[mode]}] {t}"
                    speak_text = t

                def update_ui_and_speak():
                    self.result_text.delete("1.0", tk.END)
                    self.result_text.insert(tk.END, display_text)
                    if speak_text:
                        self.status_var.set("VOICEVOX 音声合成・再生中...")
                        threading.Thread(
                            target=self._speak_worker, args=(speak_text,), daemon=True
                        ).start()
                    else:
                        self.status_var.set("テキストが検出されませんでした")

                self.root.after(0, update_ui_and_speak)
            except Exception as exc:
                err_msg = str(exc)
                self.root.after(0, lambda: self.status_var.set("エラーが発生しました"))
                self.root.after(0, lambda: messagebox.showerror("OCR/読み上げエラー", err_msg))

        threading.Thread(target=worker, daemon=True).start()

    def _speak_worker(self, text: str):
        try:
            self.speaker.speak(text)
            self.root.after(0, lambda: self.status_var.set("読み上げ完了"))
        except Exception as exc:
            err_msg = str(exc)
            self.root.after(0, lambda: self.status_var.set("読み上げエラー"))
            self.root.after(0, lambda: messagebox.showerror("VOICEVOX 読み上げエラー", err_msg))

    def _stop_speaking(self):
        self.speaker.stop()
        self.status_var.set("読み上げを停止しました")

    def _toggle_compact_mode(self):
        """縮小モード（読み上げ4種＋停止＋モード切替の画面）と通常画面を切り替える"""
        to_compact = not self.compact_mode_var.get()
        self.compact_mode_var.set(to_compact)

        if to_compact:
            for w in self.full_sections:
                w.pack_forget()
            self.main_frame.configure(padding=6)
            self.compact_frame.pack(fill=tk.BOTH, expand=True)
            self.mode_toggle_text_var.set("通常画面")
            self.root.geometry(self.COMPACT_GEOMETRY)
        else:
            self.compact_frame.pack_forget()
            self.main_frame.configure(padding=12)
            self._pack_full_sections()
            self.mode_toggle_text_var.set("縮小モード")
            self.root.geometry(self.NORMAL_GEOMETRY)

    def _pack_full_sections(self):
        self.preset_frame.pack(fill=tk.X, pady=(0, 8))
        self.region_frame.pack(fill=tk.X, pady=(0, 8))
        self.img_frame.pack(fill=tk.X, pady=(0, 8))
        self.action_frame.pack(fill=tk.X, pady=(0, 8))
        self.result_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 6))
        self.status_bar.pack(fill=tk.X)

    def _build_ui(self):
        self.main_frame = ttk.Frame(self.root, padding=12)
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        # --- 縮小モード用フレーム ---
        self.compact_frame = ttk.Frame(self.main_frame)
        c_btn_opts = {"padding": (8, 5)}
        ttk.Button(
            self.compact_frame, text="1行目を読む", command=lambda: self._run_read_mode("line1"), **c_btn_opts
        ).pack(fill=tk.X, pady=2)
        ttk.Button(
            self.compact_frame, text="2行目を読む", command=lambda: self._run_read_mode("line2"), **c_btn_opts
        ).pack(fill=tk.X, pady=2)
        ttk.Button(
            self.compact_frame, text="中央を読む", command=lambda: self._run_read_mode("center"), **c_btn_opts
        ).pack(fill=tk.X, pady=2)
        ttk.Button(
            self.compact_frame, text="両方を読む", command=lambda: self._run_read_mode("both"), **c_btn_opts
        ).pack(fill=tk.X, pady=2)
        ttk.Button(
            self.compact_frame, text="停止", command=self._stop_speaking, **c_btn_opts
        ).pack(fill=tk.X, pady=(2, 6))
        ttk.Button(
            self.compact_frame, textvariable=self.mode_toggle_text_var, command=self._toggle_compact_mode, **c_btn_opts
        ).pack(fill=tk.X, pady=(4, 2))

        # --- 通常画面用セクション ---
        self.preset_frame = ttk.LabelFrame(self.main_frame, text="範囲プリセット・VOICEVOX設定", padding=8)

        ttk.Label(self.preset_frame, text="プリセット:").pack(side=tk.LEFT, padx=(0, 6))
        self.preset_combo = ttk.Combobox(
            self.preset_frame,
            textvariable=self.preset_var,
            values=list(self.config.get("presets", {}).keys()),
            state="readonly",
            width=20,
        )
        self.preset_combo.pack(side=tk.LEFT, padx=(0, 6))
        self.preset_combo.bind("<<ComboboxSelected>>", lambda e: self._load_active_preset_to_vars())

        ttk.Button(self.preset_frame, text="保存", command=self._save_current_as_preset).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(self.preset_frame, text="削除", command=self._delete_preset).pack(side=tk.LEFT, padx=2)

        ttk.Label(self.preset_frame, text="話者ID:").pack(side=tk.LEFT, padx=(14, 4))
        ttk.Spinbox(
            self.preset_frame, from_=0, to=999, textvariable=self.speaker_id_var, width=6
        ).pack(side=tk.LEFT)

        self.region_frame = ttk.LabelFrame(self.main_frame, text="OCR範囲設定（X, Y, 幅, 高さ）", padding=8)

        rows = [
            ("line1", "1行目"),
            ("line2", "2行目"),
            ("center", "中央"),
        ]
        for idx, (key, jp_label) in enumerate(rows):
            row = ttk.Frame(self.region_frame)
            row.pack(fill=tk.X, pady=3)

            ttk.Label(row, text=f"{jp_label}:", width=8).pack(side=tk.LEFT)
            for dim, dim_jp in (("left", "X"), ("top", "Y"), ("width", "幅"), ("height", "高さ")):
                ttk.Label(row, text=f"{dim_jp}:").pack(side=tk.LEFT, padx=(6, 2))
                entry = ttk.Entry(row, textvariable=self.region_vars[key][dim], width=7)
                entry.pack(side=tk.LEFT)

            ttk.Button(
                row,
                text="画面ドラッグで指定",
                command=lambda k=key, lbl=jp_label: self._open_overlay_selector(k, lbl),
            ).pack(side=tk.LEFT, padx=(12, 0))

        self.img_frame = ttk.LabelFrame(self.main_frame, text="画像補正・ルビ除去設定", padding=8)

        top_img_row = ttk.Frame(self.img_frame)
        top_img_row.pack(fill=tk.X, pady=2)

        ttk.Label(top_img_row, text="コントラスト:").pack(side=tk.LEFT)
        ttk.Scale(
            top_img_row,
            from_=0.5,
            to=3.0,
            variable=self.contrast_var,
            orient=tk.HORIZONTAL,
            length=140,
        ).pack(side=tk.LEFT, padx=4)
        ttk.Label(top_img_row, textvariable=self.contrast_var, width=5).pack(side=tk.LEFT)

        ttk.Label(top_img_row, text="余白(px):").pack(side=tk.LEFT, padx=(18, 2))
        ttk.Spinbox(
            top_img_row, from_=0, to=100, textvariable=self.padding_var, width=6
        ).pack(side=tk.LEFT)

        bot_img_row = ttk.Frame(self.img_frame)
        bot_img_row.pack(fill=tk.X, pady=(6, 2))

        ttk.Checkbutton(
            bot_img_row,
            text="ルビを除去する（小さい文字塊を除外）",
            variable=self.remove_ruby_var,
        ).pack(side=tk.LEFT)

        ttk.Label(bot_img_row, text="ルビ判定高さ比率:").pack(side=tk.LEFT, padx=(16, 4))
        ttk.Scale(
            bot_img_row,
            from_=0.2,
            to=0.85,
            variable=self.ruby_ratio_var,
            orient=tk.HORIZONTAL,
            length=140,
        ).pack(side=tk.LEFT, padx=4)
        ttk.Label(bot_img_row, textvariable=self.ruby_ratio_var, width=5).pack(side=tk.LEFT)

        self.action_frame = ttk.LabelFrame(self.main_frame, text="OCR抽出＆読み上げ", padding=10)

        btn_style = {"padding": (10, 8)}
        ttk.Button(
            self.action_frame, text="1行目を読む", command=lambda: self._run_read_mode("line1"), **btn_style
        ).pack(side=tk.LEFT, padx=3, expand=True, fill=tk.X)
        ttk.Button(
            self.action_frame, text="2行目を読む", command=lambda: self._run_read_mode("line2"), **btn_style
        ).pack(side=tk.LEFT, padx=3, expand=True, fill=tk.X)
        ttk.Button(
            self.action_frame, text="中央を読む", command=lambda: self._run_read_mode("center"), **btn_style
        ).pack(side=tk.LEFT, padx=3, expand=True, fill=tk.X)
        ttk.Button(
            self.action_frame, text="両方を読む（1+2行目）", command=lambda: self._run_read_mode("both"), **btn_style
        ).pack(side=tk.LEFT, padx=3, expand=True, fill=tk.X)
        ttk.Button(
            self.action_frame, text="停止", command=self._stop_speaking, padding=(8, 8)
        ).pack(side=tk.LEFT, padx=(6, 3))
        ttk.Button(
            self.action_frame, textvariable=self.mode_toggle_text_var, command=self._toggle_compact_mode, padding=(8, 8)
        ).pack(side=tk.LEFT, padx=(3, 0))

        self.result_frame = ttk.LabelFrame(self.main_frame, text="抽出結果テキスト", padding=8)

        self.result_text = tk.Text(self.result_frame, height=8, wrap=tk.WORD, font=("Meiryo UI", 11))
        self.result_text.pack(fill=tk.BOTH, expand=True)

        self.status_bar = ttk.Label(self.main_frame, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)

        self.full_sections = [
            self.preset_frame,
            self.region_frame,
            self.img_frame,
            self.action_frame,
            self.result_frame,
            self.status_bar,
        ]
        self._pack_full_sections()

    def _on_close(self):
        try:
            self._save_config()
            self.speaker.stop()
        finally:
            self.root.destroy()


def main():
    root = tk.Tk()
    app = GameTextOCRApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()