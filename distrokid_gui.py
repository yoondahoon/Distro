# -*- coding: utf-8 -*-
"""
DistroKid Auto Uploader - GUI Version
"""

import sys, os, json, asyncio, threading
from pathlib import Path
from datetime import datetime

import customtkinter as ctk
from tkinter import filedialog, messagebox

from playwright.async_api import async_playwright

# ── 기본 설정 ─────────────────────────────────────────────────
COOKIES_FILE = str(Path.home() / "distrokid_cookies.json")
CONFIG_FILE  = str(Path.home() / "distrokid_config.json")
AUDIO_EXTS   = {".mp3", ".wav", ".m4a", ".flac", ".aiff", ".wma"}

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_config(data):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


# ── Playwright 자동화 ─────────────────────────────────────────
async def save_cookies(context):
    cookies = await context.cookies()
    with open(COOKIES_FILE, "w", encoding="utf-8") as f:
        json.dump(cookies, f)


async def load_cookies(context):
    if not os.path.exists(COOKIES_FILE):
        return False
    with open(COOKIES_FILE, encoding="utf-8") as f:
        await context.add_cookies(json.load(f))
    return True


async def set_value_js(page, selector, value):
    await page.evaluate(f"""
        var el = document.querySelector('{selector}');
        if (el) {{
            Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value')
                .set.call(el, '{value}');
            el.dispatchEvent(new Event('input', {{bubbles:true}}));
            el.dispatchEvent(new Event('change', {{bubbles:true}}));
        }}
    """)


async def wait_for_2fa(page, log):
    log("브라우저에서 2FA 코드를 입력하고 DONE을 눌러주세요...")
    for _ in range(600):
        await page.wait_for_timeout(500)
        if await page.locator("text=2-Step Authentication").count() == 0:
            log("2FA 완료 감지")
            await page.wait_for_timeout(1500)
            return
    log("2FA 타임아웃 - 계속 진행")


async def upload_one(page, audio_file, album_cover, songwriter_first,
                     songwriter_last, release_date, genre, log):
    title = audio_file.stem
    log(f"\n{'='*45}")
    log(f"업로드: {audio_file.name}")
    log(f"{'='*45}")

    # 1. Release Date
    try:
        await set_value_js(page, "input#release-date-dp", release_date)
        log(f"[1] Release Date: {release_date} ✓")
    except Exception as e:
        log(f"[1] Release Date 실패: {e}")

    # 2. Genre
    try:
        await page.select_option("select#genrePrimary", label=genre)
        log(f"[2] Genre: {genre} ✓")
    except Exception as e:
        log(f"[2] Genre 실패: {e}")
    await page.wait_for_timeout(400)

    # 3. Album Cover
    if album_cover and os.path.exists(album_cover):
        try:
            await page.locator("input#artwork").set_input_files(album_cover)
            await page.wait_for_timeout(2000)
            log(f"[3] Album Cover: {Path(album_cover).name} ✓")
        except Exception as e:
            log(f"[3] Album Cover 실패: {e}")
    else:
        log("[3] Album Cover: 파일 없음, 건너뜀")

    # 4. Song Title
    try:
        t = page.locator(".uploadFileTitle").first
        await t.fill(title)
        await t.dispatch_event("input")
        log(f"[4] Song Title: {title} ✓")
    except Exception as e:
        log(f"[4] Song Title 실패: {e}")

    # 5. Audio File
    try:
        await page.locator("input#js-track-upload-1").set_input_files(str(audio_file))
        log(f"[5] Audio: {audio_file.name} (처리 중...)")
        await page.wait_for_timeout(4000)
        log("[5] Audio ✓")
    except Exception as e:
        log(f"[5] Audio 실패: {e}")

    await page.bring_to_front()

    # 6. Songwriter
    try:
        await page.fill("input[name='songwriter_real_name_first1']", songwriter_first)
        await page.fill("input[name='songwriter_real_name_last1']", songwriter_last)
        log(f"[6] Songwriter: {songwriter_first} {songwriter_last} ✓")
    except Exception as e:
        log(f"[6] Songwriter 실패: {e}")

    # 7. Performer
    try:
        perf = page.locator("select#track-1-performer-1-role")
        await perf.scroll_into_view_if_needed()
        await perf.select_option(label="Vocal accompaniment", force=True)
        await page.fill("input#track-1-performer-1-name",
                        f"{songwriter_first} {songwriter_last}")
        log(f"[7] Performer: Vocal accompaniment – {songwriter_first} {songwriter_last} ✓")
    except Exception as e:
        try:
            await page.evaluate("""
                var s=document.querySelector('select#track-1-performer-1-role');
                if(s){for(var o of s.options){if(o.text=='Vocal accompaniment'){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));break;}}}
            """)
            await page.evaluate(f"""
                var n=document.querySelector('input#track-1-performer-1-name');
                if(n){{n.value='{songwriter_first} {songwriter_last}';n.dispatchEvent(new Event('input',{{bubbles:true}}));}}
            """)
            log(f"[7] Performer ✓ (JS)")
        except Exception as e2:
            log(f"[7] Performer 실패: {e2}")

    # 8. Producer
    try:
        prod = page.locator("select#track-1-producer-1-role")
        await prod.scroll_into_view_if_needed()
        await prod.select_option(label="Producer", force=True)
        await page.fill("input#track-1-producer-1-name",
                        f"{songwriter_first} {songwriter_last}")
        log(f"[8] Producer: {songwriter_first} {songwriter_last} ✓")
    except Exception as e:
        try:
            await page.evaluate("""
                var s=document.querySelector('select#track-1-producer-1-role');
                if(s){for(var o of s.options){if(o.text=='Producer'){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));break;}}}
            """)
            await page.evaluate(f"""
                var n=document.querySelector('input#track-1-producer-1-name');
                if(n){{n.value='{songwriter_first} {songwriter_last}';n.dispatchEvent(new Event('input',{{bubbles:true}}));}}
            """)
            log(f"[8] Producer ✓ (JS)")
        except Exception as e2:
            log(f"[8] Producer 실패: {e2}")

    # 9. 필수 체크박스
    try:
        cnt = 0
        for cb_id in ["areyousureyoutube", "areyousurenonstandardscaps",
                      "areyousurepromoservices", "areyousurerecorded",
                      "areyoushureotherartist", "areyoushureterms"]:
            cb = page.locator(f"input#{cb_id}")
            if await cb.count() > 0 and await cb.is_visible():
                if not await cb.is_checked():
                    await cb.scroll_into_view_if_needed()
                    await cb.check(force=True)
                    await page.wait_for_timeout(300)
                    cnt += 1

        # class=areyousure fallback
        for cb in await page.locator("input.areyousure").all():
            if await cb.is_visible() and not await cb.is_checked():
                await cb.scroll_into_view_if_needed()
                await cb.check(force=True)
                await page.wait_for_timeout(300)
                cnt += 1

        log(f"[9] 체크박스 {cnt}개 완료 ✓")
    except Exception as e:
        log(f"[9] 체크박스 실패: {e}")

    log(f"\n완료! 브라우저에서 확인 후 Upload 버튼을 눌러주세요.")


async def run_automation(songs_folder, album_cover, songwriter_first,
                         songwriter_last, genre, log, on_done):
    release_date = datetime.today().strftime("%Y-%m-%d")
    audio_files = sorted(f for f in Path(songs_folder).iterdir()
                         if f.suffix.lower() in AUDIO_EXTS)

    if not audio_files:
        log("오디오 파일이 없습니다.")
        on_done()
        return

    log(f"{len(audio_files)}개 파일 발견")
    for f in audio_files:
        log(f"  - {f.name}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=150)
        context = await browser.new_context(viewport={"width": 1400, "height": 900})
        await load_cookies(context)
        page = await context.new_page()

        await page.goto("https://distrokid.com/new/")
        await page.wait_for_load_state("networkidle", timeout=30000)

        if await page.locator("text=2-Step Authentication").count() > 0:
            await wait_for_2fa(page, log)
            await save_cookies(context)
            await page.goto("https://distrokid.com/new/")
            await page.wait_for_load_state("networkidle", timeout=30000)
        elif "signin" in page.url or "login" in page.url:
            log("로그인이 필요합니다. 브라우저에서 로그인하세요...")
            await page.wait_for_url(
                lambda url: "signin" not in url and "login" not in url,
                timeout=300000
            )
            if await page.locator("text=2-Step Authentication").count() > 0:
                await wait_for_2fa(page, log)
            await save_cookies(context)
            await page.goto("https://distrokid.com/new/")
            await page.wait_for_load_state("networkidle", timeout=30000)

        for audio_file in audio_files:
            try:
                await upload_one(page, audio_file, album_cover,
                                 songwriter_first, songwriter_last,
                                 release_date, genre, log)
                log("\n다음 곡을 업로드하려면 Upload 버튼을 누른 후 창을 닫지 마세요.")
                # 다음 곡: 페이지 다시 로드
                if audio_files.index(audio_file) < len(audio_files) - 1:
                    await page.wait_for_timeout(3000)
                    await page.goto("https://distrokid.com/new/")
                    await page.wait_for_load_state("networkidle", timeout=30000)
            except Exception as e:
                log(f"오류: {e}")

        log("\n모든 파일 처리 완료!")
        on_done()

        try:
            await page.wait_for_event("close", timeout=0)
        except Exception:
            pass


# ── GUI ───────────────────────────────────────────────────────
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("DistroKid Auto Uploader")
        self.geometry("750x700")
        self.resizable(False, False)

        cfg = load_config()

        # ── 헤더
        ctk.CTkLabel(self, text="DistroKid Auto Uploader",
                     font=ctk.CTkFont(size=22, weight="bold")).pack(pady=(20, 4))
        ctk.CTkLabel(self, text="자동으로 DistroKid에 음악을 업로드합니다",
                     font=ctk.CTkFont(size=13), text_color="gray").pack(pady=(0, 16))

        # ── 폼 프레임
        form = ctk.CTkFrame(self)
        form.pack(padx=24, fill="x")

        def row(parent, label, default=""):
            ctk.CTkLabel(parent, text=label, width=130, anchor="w").grid(
                row=row.n, column=0, padx=(12, 4), pady=6, sticky="w")
            var = ctk.StringVar(value=default)
            entry = ctk.CTkEntry(parent, textvariable=var, width=420)
            entry.grid(row=row.n, column=1, padx=4, pady=6)
            row.n += 1
            return var, entry
        row.n = 0

        # 노래 폴더
        ctk.CTkLabel(form, text="노래 폴더", width=130, anchor="w").grid(
            row=0, column=0, padx=(12, 4), pady=8, sticky="w")
        self.folder_var = ctk.StringVar(value=cfg.get("songs_folder", ""))
        folder_entry = ctk.CTkEntry(form, textvariable=self.folder_var, width=340)
        folder_entry.grid(row=0, column=1, padx=4, pady=8, sticky="w")
        ctk.CTkButton(form, text="찾기", width=70,
                      command=self.browse_folder).grid(row=0, column=2, padx=4, pady=8)
        row.n = 1

        # 앨범 커버
        ctk.CTkLabel(form, text="앨범 커버", width=130, anchor="w").grid(
            row=1, column=0, padx=(12, 4), pady=8, sticky="w")
        self.cover_var = ctk.StringVar(value=cfg.get("album_cover", ""))
        cover_entry = ctk.CTkEntry(form, textvariable=self.cover_var, width=340)
        cover_entry.grid(row=1, column=1, padx=4, pady=8, sticky="w")
        ctk.CTkButton(form, text="찾기", width=70,
                      command=self.browse_cover).grid(row=1, column=2, padx=4, pady=8)
        row.n = 2

        # Songwriter First / Last
        ctk.CTkLabel(form, text="이름 (First)", width=130, anchor="w").grid(
            row=2, column=0, padx=(12, 4), pady=8, sticky="w")
        self.first_var = ctk.StringVar(value=cfg.get("first_name", "Jay"))
        ctk.CTkEntry(form, textvariable=self.first_var, width=200).grid(
            row=2, column=1, padx=4, pady=8, sticky="w")
        row.n = 3

        ctk.CTkLabel(form, text="성 (Last)", width=130, anchor="w").grid(
            row=3, column=0, padx=(12, 4), pady=8, sticky="w")
        self.last_var = ctk.StringVar(value=cfg.get("last_name", "Suh"))
        ctk.CTkEntry(form, textvariable=self.last_var, width=200).grid(
            row=3, column=1, padx=4, pady=8, sticky="w")
        row.n = 4

        # Genre
        ctk.CTkLabel(form, text="Genre", width=130, anchor="w").grid(
            row=4, column=0, padx=(12, 4), pady=8, sticky="w")
        self.genre_var = ctk.StringVar(value=cfg.get("genre", "Jazz"))
        ctk.CTkOptionMenu(form, variable=self.genre_var, width=200,
                          values=["Jazz", "Pop", "Rock", "R&B", "Hip-Hop",
                                  "Electronic", "Classical", "Country",
                                  "Latin", "Reggae", "Blues", "Folk"]).grid(
            row=4, column=1, padx=4, pady=8, sticky="w")

        # ── 버튼
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(pady=16)
        self.start_btn = ctk.CTkButton(
            btn_frame, text="▶  업로드 시작", width=200, height=44,
            font=ctk.CTkFont(size=15, weight="bold"),
            command=self.start_upload)
        self.start_btn.pack(side="left", padx=8)
        ctk.CTkButton(
            btn_frame, text="설정 저장", width=120, height=44,
            fg_color="gray30", hover_color="gray40",
            command=self.save_settings).pack(side="left", padx=8)

        # ── 로그
        ctk.CTkLabel(self, text="진행 상황", font=ctk.CTkFont(size=13, weight="bold"),
                     anchor="w").pack(padx=24, fill="x")
        self.log_box = ctk.CTkTextbox(self, height=250, font=ctk.CTkFont(family="Consolas", size=12))
        self.log_box.pack(padx=24, pady=(4, 20), fill="both", expand=True)
        self.log_box.configure(state="disabled")

    def browse_folder(self):
        path = filedialog.askdirectory(title="노래 폴더 선택")
        if path:
            self.folder_var.set(path)

    def browse_cover(self):
        path = filedialog.askopenfilename(
            title="앨범 커버 선택",
            filetypes=[("이미지", "*.png *.jpg *.jpeg *.webp"), ("모든 파일", "*.*")])
        if path:
            self.cover_var.set(path)

    def save_settings(self):
        save_config({
            "songs_folder": self.folder_var.get(),
            "album_cover":  self.cover_var.get(),
            "first_name":   self.first_var.get(),
            "last_name":    self.last_var.get(),
            "genre":        self.genre_var.get(),
        })
        self.log("설정 저장 완료")

    def log(self, msg):
        def _write():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        self.after(0, _write)

    def start_upload(self):
        folder = self.folder_var.get().strip()
        cover  = self.cover_var.get().strip()
        first  = self.first_var.get().strip()
        last   = self.last_var.get().strip()
        genre  = self.genre_var.get().strip()

        if not folder or not os.path.isdir(folder):
            messagebox.showerror("오류", "노래 폴더를 선택해주세요.")
            return
        if not first or not last:
            messagebox.showerror("오류", "Songwriter 이름을 입력해주세요.")
            return

        self.start_btn.configure(state="disabled", text="업로드 중...")
        self.save_settings()

        def run():
            asyncio.run(run_automation(
                folder, cover, first, last, genre,
                self.log, self.on_done))

        threading.Thread(target=run, daemon=True).start()

    def on_done(self):
        self.after(0, lambda: self.start_btn.configure(
            state="normal", text="▶  업로드 시작"))


if __name__ == "__main__":
    app = App()
    app.mainloop()
