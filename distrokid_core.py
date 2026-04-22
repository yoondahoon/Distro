# -*- coding: utf-8 -*-
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import asyncio, os, json
from pathlib import Path
from datetime import datetime
from playwright.async_api import async_playwright

# ============================================================
# CONFIG
# ============================================================
SONGS_FOLDER = r"E:\MortonLab\Song\20_Anillo Ajeno"
ALBUM_COVER  = r"F:\Downloads\Album cover.png"
COOKIES_FILE = r"C:\Users\D\distrokid_cookies.json"

SONGWRITER_FIRST = "Jay"
SONGWRITER_LAST  = "Suh"
RELEASE_DATE     = datetime.today().strftime("%Y-%m-%d")   # YYYY-MM-DD
GENRE            = "Jazz"
AUDIO_EXTS       = {".mp3", ".wav", ".m4a", ".flac", ".aiff", ".wma"}
# ============================================================


def get_audio_files():
    return sorted(f for f in Path(SONGS_FOLDER).iterdir()
                  if f.suffix.lower() in AUDIO_EXTS)


async def save_cookies(context):
    with open(COOKIES_FILE, "w", encoding="utf-8") as f:
        json.dump(await context.cookies(), f)
    print("[쿠키 저장 완료]")


async def load_cookies(context):
    if not os.path.exists(COOKIES_FILE):
        return False
    with open(COOKIES_FILE, "r", encoding="utf-8") as f:
        await context.add_cookies(json.load(f))
    print("[저장된 쿠키 로드 완료]")
    return True


async def ss(page, name):
    p = f"C:/Users/D/dk_{name}.png"
    await page.screenshot(path=p)
    print(f"  [스크린샷: {p}]")


async def wait_for_2fa(page):
    print("\n[브라우저에서 2FA 코드를 입력하고 DONE 버튼을 눌러주세요]")
    for _ in range(600):
        await page.wait_for_timeout(500)
        if await page.locator("text=2-Step Authentication").count() == 0:
            print("[2FA 완료 감지]")
            await page.wait_for_timeout(1500)
            return
    print("[2FA 타임아웃 - 계속 진행]")


async def set_value_js(page, selector, value):
    """숨겨진 input 필드도 JS로 값 설정"""
    await page.evaluate(f"""
        var el = document.querySelector('{selector}');
        if (el) {{
            var nativeInputValueSetter = Object.getOwnPropertyDescriptor(
                window.HTMLInputElement.prototype, 'value').set;
            nativeInputValueSetter.call(el, '{value}');
            el.dispatchEvent(new Event('input', {{ bubbles: true }}));
            el.dispatchEvent(new Event('change', {{ bubbles: true }}));
        }}
    """)


async def fill_form(page, audio_file: Path):
    title = audio_file.stem
    print(f"\n{'='*55}")
    print(f"  파일: {audio_file.name}")
    print(f"  제목: {title}")
    print(f"{'='*55}")

    await ss(page, "01_start")

    # ── 1. Release Date ───────────────────────────────────────
    print("[1] Release Date:", RELEASE_DATE)
    try:
        # JS로 직접 설정 (커스텀 datepicker 우회)
        await set_value_js(page, "input#release-date-dp", RELEASE_DATE)
        print("    OK (JS 방식)")
    except Exception as e:
        print(f"    FAIL: {e}")

    # ── 2. Genre ──────────────────────────────────────────────
    print("[2] Genre:", GENRE)
    try:
        await page.select_option("select#genrePrimary", label=GENRE)
        print("    OK")
    except Exception as e:
        print(f"    FAIL: {e}")

    await page.wait_for_timeout(500)
    await ss(page, "02_genre")

    # ── 3. Album Cover ────────────────────────────────────────
    print("[3] Album Cover:", Path(ALBUM_COVER).name)
    try:
        await page.locator("input#artwork").set_input_files(ALBUM_COVER)
        await page.wait_for_timeout(2500)
        print("    OK")
    except Exception as e:
        print(f"    FAIL: {e}")

    await ss(page, "03_cover")

    # ── 4. Song Title ─────────────────────────────────────────
    print("[4] Song Title:", title)
    try:
        # class="uploadFileTitle track_1"
        title_input = page.locator(".uploadFileTitle").first
        await title_input.fill(title)
        await title_input.dispatch_event("input")
        print("    OK")
    except Exception as e:
        print(f"    FAIL: {e}")

    # ── 5. Audio File ─────────────────────────────────────────
    print("[5] Audio Upload:", audio_file.name)
    try:
        await page.locator("input#js-track-upload-1").set_input_files(str(audio_file))
        print("    OK (업로드 중...)")
        await page.wait_for_timeout(5000)
    except Exception as e:
        print(f"    FAIL: {e}")

    await ss(page, "04_audio")

    # ── 6. Songwriter ─────────────────────────────────────────
    print("[6] Songwriter:", SONGWRITER_FIRST, SONGWRITER_LAST)
    try:
        await page.fill("input[name='songwriter_real_name_first1']", SONGWRITER_FIRST)
        # middle name 비워두기 (기본값 비어있으므로 pass)
        await page.fill("input[name='songwriter_real_name_last1']", SONGWRITER_LAST)
        print("    OK")
    except Exception as e:
        print(f"    FAIL: {e}")

    await ss(page, "05_songwriter")
    await page.bring_to_front()

    # ── 7. Performer ──────────────────────────────────────────
    print("[7] Performer: Vocal accompaniment -", SONGWRITER_FIRST, SONGWRITER_LAST)
    try:
        perf_role = page.locator("select#track-1-performer-1-role")
        await perf_role.scroll_into_view_if_needed()
        await perf_role.select_option(label="Vocal accompaniment", force=True)
        await page.fill("input#track-1-performer-1-name", f"{SONGWRITER_FIRST} {SONGWRITER_LAST}")
        print("    OK")
    except Exception as e:
        # JS fallback
        try:
            await page.evaluate("""
                var s = document.querySelector('select#track-1-performer-1-role');
                if (s) { for(var o of s.options){ if(o.text=='Vocal accompaniment'){s.value=o.value; s.dispatchEvent(new Event('change',{bubbles:true})); break;} } }
            """)
            await page.evaluate(f"""
                var n = document.querySelector('input#track-1-performer-1-name');
                if (n) {{ n.value = '{SONGWRITER_FIRST} {SONGWRITER_LAST}'; n.dispatchEvent(new Event('input',{{bubbles:true}})); }}
            """)
            print("    OK (JS fallback)")
        except Exception as e2:
            print(f"    FAIL: {e2}")

    # ── 8. Producer ───────────────────────────────────────────
    print("[8] Producer:", SONGWRITER_FIRST, SONGWRITER_LAST)
    try:
        prod_role = page.locator("select#track-1-producer-1-role")
        await prod_role.scroll_into_view_if_needed()
        await prod_role.select_option(label="Producer", force=True)
        await page.fill("input#track-1-producer-1-name", f"{SONGWRITER_FIRST} {SONGWRITER_LAST}")
        print("    OK")
    except Exception as e:
        try:
            await page.evaluate("""
                var s = document.querySelector('select#track-1-producer-1-role');
                if (s) { for(var o of s.options){ if(o.text=='Producer'){s.value=o.value; s.dispatchEvent(new Event('change',{bubbles:true})); break;} } }
            """)
            await page.evaluate(f"""
                var n = document.querySelector('input#track-1-producer-1-name');
                if (n) {{ n.value = '{SONGWRITER_FIRST} {SONGWRITER_LAST}'; n.dispatchEvent(new Event('input',{{bubbles:true}})); }}
            """)
            print("    OK (JS fallback)")
        except Exception as e2:
            print(f"    FAIL: {e2}")

    await ss(page, "06_credits")

    # ── 9. 필수 체크박스 (areyousure class, 보이는 것만) ────
    print("[9] 필수 체크박스 처리 중...")
    try:
        # 정확한 ID로 하나씩 체크 (숨겨진 것 제외)
        mandatory_ids = [
            "areyousureyoutube",
            "areyousurenonstandardscaps",
            "areyousurepromoservices",
            "areyousurerecorded",
            "areyoushureotherartist",
            "areyoushureterms",
            "checkboxPreserveNonStandardCaps",
        ]
        cnt = 0
        for cb_id in mandatory_ids:
            cb = page.locator(f"input#{cb_id}")
            if await cb.count() > 0:
                try:
                    is_visible = await cb.is_visible()
                    is_checked = await cb.is_checked()
                    if is_visible and not is_checked:
                        await cb.scroll_into_view_if_needed()
                        await cb.check(force=True)
                        await page.wait_for_timeout(400)
                        cnt += 1
                except Exception:
                    pass

        # 위에서 못 찾은 경우 class=areyousure 로 fallback
        areyousure_cbs = await page.locator("input.areyousure").all()
        for cb in areyousure_cbs:
            try:
                if await cb.is_visible() and not await cb.is_checked():
                    await cb.scroll_into_view_if_needed()
                    await cb.check(force=True)
                    await page.wait_for_timeout(400)
                    cnt += 1
            except Exception:
                pass

        print(f"    OK - {cnt}개 체크 완료")
    except Exception as e:
        print(f"    FAIL: {e}")

    await ss(page, "07_final")

    print("\n" + "="*55)
    print("  폼 작성 완료!")
    print("  브라우저에서 확인 후 Upload 버튼을 눌러주세요.")
    print("="*55)


async def main():
    audio_files = get_audio_files()
    if not audio_files:
        print(f"오디오 파일 없음: {SONGS_FOLDER}")
        return
    print(f"발견된 파일: {[f.name for f in audio_files]}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=150)
        context = await browser.new_context(viewport={"width": 1400, "height": 900})
        await load_cookies(context)
        page = await context.new_page()

        await page.goto("https://distrokid.com/new/")
        await page.wait_for_load_state("networkidle", timeout=30000)
        await ss(page, "00_init")

        # 2FA 또는 로그인 필요한지 체크
        if await page.locator("text=2-Step Authentication").count() > 0:
            await wait_for_2fa(page)
            await save_cookies(context)
            await page.goto("https://distrokid.com/new/")
            await page.wait_for_load_state("networkidle", timeout=30000)

        await fill_form(page, audio_files[0])

        print("\n[브라우저가 열려있습니다. 직접 닫으면 종료됩니다]")
        try:
            await page.wait_for_event("close", timeout=0)
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(main())
