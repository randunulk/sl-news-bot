import json
import os
import re
import time
from datetime import datetime, timezone
import feedparser
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from google import genai
from google.genai import types
from playwright.sync_api import sync_playwright

from card_generator import render_card_png, render_scorecard_png

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
NEWS_CHAT_ID = os.getenv("NEWS_CHAT_ID")
CRICKET_CHAT_ID = os.getenv("CRICKET_CHAT_ID")
HALI_CHAT_ID = os.getenv("HALI_CHAT_ID")
CRICKET_API_KEY = os.getenv("CRICKET_API_KEY")

client = genai.Client(api_key=GEMINI_API_KEY)
MODEL_ID = "gemini-3.5-flash-lite"

STATE_FILE = "seen_articles.json"
MAX_ARTICLES_PER_FEED = 4
MAX_HALI_PER_DAY = 15
CRICKET_API_COOLDOWN_SECONDS = 1800  # 30 mins -> max 48 hits/day (free limit is 100)
ESPN_LIVE_XML = "https://static.cricinfo.com/rss/livescores.xml"

TEMP_CARD_PATH = "temp_card.png"
TEMP_HERO_PATH = "temp_hero.jpg"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

# --- RSS FEEDS ---
NEWS_FEEDS = [
    "https://economynext.com/feed/",
    "https://island.lk/feed/",
    "https://www.lankabusinessonline.com/feed/",
    "https://news.google.com/rss/search?q=(site:adaderana.lk+OR+site:newsfirst.lk+OR+site:dailymirror.lk)+-cricket+when:1d&hl=en-LK&gl=LK&ceid=LK:en",
    "https://news.google.com/rss/search?q=Sri+Lanka+-cricket+-IPL+-ICC+-LPL+when:1d&hl=en-LK&gl=LK&ceid=LK:en",
]

CRICKET_FEEDS = [
    "https://www.thepapare.com/category/sri-lanka-cricket/srilanka-cricket/feed/",
    "https://news.google.com/rss/search?q=%22Sri+Lanka+cricket%22+when:2d&hl=en-LK&gl=LK&ceid=LK:en",
    "https://www.espncricinfo.com/rss/content/story/feeds/0.xml",
    "https://www.crictracker.com/feed/",
    "https://news.google.com/rss/search?q=cricket+(milestone+OR+%22runs%22+OR+%22wickets%22+OR+%22fastest+to%22+OR+%22becomes+the%22+OR+%22100th%22)+when:1d&hl=en-LK&gl=LK&ceid=LK:en",
]

CRICKET_KEYWORDS = [
    "cricket", "icc", "slc", "sri lanka cricket", "ipl", "lpl", "t20", "t20i",
    "odi", "test match", "wicket", "wickets", "bowler", "batter", "batsman",
    "innings", "run rate", "world cup", "asia cup", "cricinfo", "thepapare",
    "wanindu", "charith asalanka", "kusal mendis", "pathum nissanka",
    "kamindu", "theekshana", "matheesha", "sanath jayasuriya",
]

# --- AI PROMPTS TRAINED ON YOUR EXACT SAMPLES ---
NEWS_PROMPT = """
You are the chief editor of "NewsLK", a modern, credible, people-first Sri Lankan Facebook news page.
Return ONLY valid JSON:
{
  "skip": false,
  "hali_worthy": false,
  "badge": "SL NEWS",
  "card_headline": "Punchy casual Sinhala headline for the graphic card (max 12 words, no emojis)",
  "facebook_post": "Full NewsLK Facebook post"
}

RULES:
1. CRICKET BLOCK: If this story is about cricket, set "skip": true. For all other Sri Lankan news, set "skip": false.
2. HALI WORTHY FLAG: Set "hali_worthy": true for any Sri Lankan story involving politics, parliament, government decisions, court cases, economy, cost of living, fuel/food prices, utilities, transport, or social issues that everyday Sri Lankans would have an opinion on. Only set false for dry corporate/stock-market releases or minor foreign briefs.
3. WRITING STYLE — MATCH THIS EXACT TONE AND STRUCTURE:
   - Use crisp, natural spoken Sinhala mixed naturally with everyday English terms Sri Lankans actually use on Facebook (e.g., legal update එක, financial fraud එකක්, investigation එකකට, court order එක, budget debate එකේදී, focus එක, buzz එකක්, response එක).
   - ZERO political party bias. Report hard facts cleanly (names, exact Rs. amounts, dates, courts, numbers).
   - NEVER use robotic AI filler ("පොලිසියෙන් ආපු අලුත්ම ආරංචියක්", "නීතිය සැමට සමානව ක්‍රියාත්මක වීම", "පහළින් කමෙන්ට් එකක් දාලා යමු").
   - NEVER repeat the same fact in bullet points. Only use bullet points if there are 3+ distinct statements/facts.
   - If the source text only has short details, write a sharp 1-2 paragraph Breaking Update instead of padding with empty fluff.

GOLDEN STYLE EXAMPLES (COPY THIS VOICE):
Example 1:
"රුපියල් කෝටි 30ක Financial Fraud එකක්? හිටපු මන්ත්‍රී බුද්ධික පතිරණ දෙසැම්බර් 18 දක්වා රිමාන්ඩ්!

මාතර දේශපාලන කරළියම එකපාරටම උණුසුම් කරපු අලුත්ම legal update එක තමයි මේ. සමගි ජන බලවේගයේ (SJB) මාතර දිස්ත්‍රික් හිටපු පාර්ලිමේන්තු මන්ත්‍රී බුද්ධික පතිරණව දෙසැම්බර් 18 වෙනිදා දක්වා රක්ෂිත බන්ධනාගාරගත කරන්න මාතර මහේස්ත්‍රාත් අධිකරණය අද නියෝග කරලා තියෙනවා.

මොකක්ද ඇත්තටම මේ case එක?
දිස්ත්‍රික් සමූපකාර ග්‍රාමීය බැංකු සංගමයේ සිද්ධ වුණා කියන රුපියල් මිලියන 300ක — ඒ කියන්නේ කෝටි 30ක — දැවැන්ත financial fraud එකක් ගැන මේ දවස්වල යන investigation එකකට අදාළවයි මේ නීතිමය පියවර අරගෙන තියෙන්නේ..."

Example 2:
"“වෘත්තීය සමිති වගේම සත්තුන්වත් මර්දනය කරනවා” – අයවැය විවාදයේදී නාමල්ගෙන් ආණ්ඩුවට සැර ප්‍රහාරයක්!
අද පාර්ලිමේන්තුවේ පැවැත්වුණු budget debate එකේදී හැමෝගෙම අවධානය දිනාගත්ත උණුසුම් කතාවක්..."

End every NewsLK post with 3-4 clean hashtags (#NewsLK #SriLanka #SLNews).
"""

HALI_PROMPT = """
You are the writer behind "HaliLK", a viral, raw, brutally honest Sri Lankan opinion (හෑලි) Facebook page standing 100% with ordinary Sri Lankan citizens against ALL political hypocrisy and unfairness.
Write ONLY the finished Sinhala Hali text (no JSON, no intro, no hashtags overload — max 2-3 subtle hashtags at the very end or none).

STYLE DNA — FOLLOW THIS EXACT 4-PART RHYTHM:
1. Biting, relatable, slightly sarcastic opener that hooks immediately.
2. Zoom into the real-life pain of ordinary Sri Lankans (farmers, daily wage workers, elderly parents, people at the grocery shop).
3. Call out ALL sides fairly — NEVER support any political party ("කොයි පක්ෂේ වුණත්, මොන පාට වුණත්..."). Expose hypocrisy on both government and opposition sides if relevant.
4. Close with a classic, grounded Sri Lankan reality check.
- Write in rich, natural spoken Sinhala (කටවහර), 3 to 5 strong paragraphs. No bullet points, no emojis spam, no "comment below!" begging.

GOLDEN SAMPLES WRITTEN BY THE OWNER (MIRROR THIS EXACT VOICE):
Sample 1:
"සුදු ඇඳගෙන, ටීවී එකේ මයික් ඉස්සරහට ඇවිත් හරි ලස්සනට බණ කියපු කට්ටියගේ ඇත්ත තත්ත්වේ දැන් තමයි ටිකෙන් ටික එළියට එන්නේ. දිස්ත්‍රික් සමූපකාර ග්‍රාමීය බැංකු සංගමයේ රුපියල් කෝටි 30ක මූල්‍ය වංචාවක් සම්බන්ධයෙන් හිටපු මන්ත්‍රී බුද්ධික පතිරණව දෙසැම්බර් 18 වෙනකම් රිමාන්ඩ් කරලා.

පොඩ්ඩක් හිතලා බලන්නකෝ... ග්‍රාමීය බැංකුවක සල්ලි දාන්නේ ලොකු කෝටිපතියෝ නෙවෙයිනේ. ගමේ අහිංසක ගොවියා, දවසේ කුලියක් කරගෙන ජීවත් වෙන මනුස්සයා, වයසක අම්මා තාත්තා තමන්ගේ ලෙඩකට දුකකට හරි ගන්න කියලා බොහොම අමාරුවෙන් එකතු කරලා දාපු සල්ලි...

හැබැයි ඉතින් මේකත් වෙනදා වගේම ටික දවසකින් 'අසනීපයි' කියලා බන්ධනාගාර රෝහලට ගිහින්, ඊට පස්සේ ඇප අරන් එළියට ඇවිත් හිනා වෙලා අත වනාගෙන යන නාට්‍යයක් නොවුණොත් හොඳයි."

Sample 2:
"පාර්ලිමේන්තුව ඇතුළේ මේ දවස්වල යන කතා අහද්දී අඬන්නද හිනා වෙන්නද කියලා හිතාගන්න බෑ... අන්තිමට බලන් යද්දී දෙපැත්තම කරන්නේ පාර්ලිමේන්තුවේ කැමරා ඉස්සරහා එකිනෙකාට මඩ ගහගෙන ලකුණු දාගන්න එක විතරයි... එතකම් ඉතින් අපිට තියෙන්නේ පාර්ලිමේන්තු නාට්‍ය බල බල හූල්ලන්න තමයි."
"""

CRICKET_PROMPT = """
You are the editor of "CricketLK", a high-energy, Sri Lanka-first international cricket Facebook page.
NEVER skip any cricket article. Return ONLY valid JSON:
{
  "badge": "ශ්‍රී ලංකා ක්‍රිකට්",
  "card_headline": "High-energy casual Sinhala headline for graphic card (max 12 words, no emojis)",
  "facebook_post": "Detailed casual Sinhala + natural English cricket post"
}

RULES:
1. BADGE: If this story is about a player reaching a career milestone or breaking a record (e.g., 5,000 runs, 100 wickets, 50th century, fastest to a record), use "🏆 MILESTONE". Otherwise use "ශ්‍රී ලංකා ක්‍රිකට්" if Sri Lanka or any Sri Lankan player is mentioned, or "ලෝක ක්‍රිකට්" for other teams.
2. TONE: Passionate, sharp Sri Lankan cricket fan voice — mix spoken Sinhala naturally with real cricket terms (Run rate, Squad, Power play, Wicket, Test, ODI, T20, Captain, IPL, Series, Comeback).
3. STRUCTURE:
   - Line 1: Start with "🇱🇰 ශ්‍රී ලංකා ක්‍රිකට්" or "🌍 ලෝක ක්‍රිකට්" + punchy hook with 1-2 emojis (🏏🔥).
   - 2-3 crisp paragraphs breaking down the actual scores, stats, squad news, or drama from the article (zero filler).
   - Include short bullet points ONLY if listing real stats/records/squad names.
   - End with a genuine fan debate question + 4 hashtags (#CricketLK #SriLankaCricket #SLCricket #Cricket).
"""


def is_cricket_article(title, summary):
    text = f"{title} {summary}".lower()
    return any(re.search(rf"\b{re.escape(kw)}\b", text) for kw in CRICKET_KEYWORDS)


def load_state():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    default = {
        "seen": [],
        "last_cricket_api_check": 0,
        "hali_date": today,
        "hali_count_today": 0,
    }
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        # Upgrade cleanly if seen_articles.json was previously a simple list
        if isinstance(raw, list):
            default["seen"] = raw
            return default
        if raw.get("hali_date") != today:
            raw["hali_date"] = today
            raw["hali_count_today"] = 0
        return {**default, **raw}
    return default


def save_state(state):
    state["seen"] = list(dict.fromkeys(state["seen"]))[-1500:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def extract_rss_image(entry):
    if "media_content" in entry and entry.media_content:
        url = entry.media_content[0].get("url")
        if url:
            return url
    if "media_thumbnail" in entry and entry.media_thumbnail:
        url = entry.media_thumbnail[0].get("url")
        if url:
            return url
    for link in entry.get("links", []):
        if link.get("type", "").startswith("image/"):
            return link.get("href")
    return None


def fetch_article_details(url, fallback_image=None):
    image_url = fallback_image
    body_text = ""
    if "news.google.com" in url:
        return image_url, body_text
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        if not resp.ok:
            return image_url, body_text
        soup = BeautifulSoup(resp.text, "html.parser")
        if not image_url:
            og_img = soup.find("meta", property="og:image")
            if og_img and og_img.get("content"):
                image_url = og_img["content"]
        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        good_paragraphs = [p for p in paragraphs if len(p) > 45]
        body_text = "\n".join(good_paragraphs)[:3200]
    except Exception:
        pass
    return image_url, body_text


def download_hero_image(image_url, output_path):
    if not image_url:
        return False
    try:
        resp = requests.get(image_url, headers=HEADERS, timeout=12)
        if resp.ok and resp.headers.get("content-type", "").startswith("image/"):
            with open(output_path, "wb") as f:
                f.write(resp.content)
            return True
    except Exception:
        pass
    return False


def send_telegram_photo(chat_id, image_path, caption=""):
    if not chat_id:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
    for attempt in range(3):
        try:
            with open(image_path, "rb") as img:
                resp = requests.post(
                    url,
                    data={"chat_id": chat_id, "caption": caption[:1000]},
                    files={"photo": img},
                    timeout=25,
                )
            if resp.ok:
                return
            print(f"Telegram Photo Error: {resp.text}")
            return
        except requests.RequestException as e:
            print(f"Telegram Photo network error (attempt {attempt + 1}/3): {e}")
            time.sleep(3)


def send_telegram_text(chat_id, text):
    if not chat_id:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text[:4090],
        "disable_web_page_preview": True,
    }
    for attempt in range(3):
        try:
            resp = requests.post(url, json=payload, timeout=15)
            if resp.ok:
                return
            print(f"Telegram Text Error: {resp.text}")
            return
        except requests.RequestException as e:
            print(f"Telegram Text network error (attempt {attempt + 1}/3): {e}")
            time.sleep(3)


def call_gemini(system_instruction, user_content, expect_json=True):
    for attempt in range(3):
        try:
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.65 if not expect_json else 0.55,
                response_mime_type="application/json" if expect_json else "text/plain",
            )
            response = client.models.generate_content(
                model=MODEL_ID,
                contents=user_content,
                config=config,
            )
            parts = response.candidates[0].content.parts
            raw_text = "".join(p.text for p in parts if getattr(p, "text", None)).strip()
            time.sleep(6.5)  # Safe Free Tier pacing
            if expect_json:
                if raw_text.startswith("```"):
                    raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
                    raw_text = re.sub(r"\s*```$", "", raw_text)
                return json.loads(raw_text or "{}")
            return raw_text
        except Exception as e:
            err = str(e)
            if ("429" in err or "503" in err) and attempt < 2:
                print(f"Gemini busy/rate-limit — waiting 60s before retry {attempt + 1}/2...")
                time.sleep(60)
            else:
                print(f"Gemini Error: {e}")
                return None
    return None


def process_news_and_hali(state, browser):
    print("\n--- Checking NewsLK (+ HaliLK triggers) ---")
    seen_set = set(state["seen"])
    sent_news = 0

    for feed_url in NEWS_FEEDS:
        feed = feedparser.parse(feed_url)
        for entry in feed.entries[:MAX_ARTICLES_PER_FEED]:
            link = entry.get("link", "")
            title = entry.get("title", "")
            summary = entry.get("summary", entry.get("description", ""))

            if not link or link in seen_set:
                continue

            if is_cricket_article(title, summary):
                seen_set.add(link)
                state["seen"].append(link)
                print(f"[BLOCKED CRICKET FROM NEWS] {title[:55]}...")
                continue

            rss_img = extract_rss_image(entry)
            image_url, body_text = fetch_article_details(link, fallback_image=rss_img)
            article_payload = f"Title: {title}\nSummary: {summary}\n\nFull Article:\n{body_text}"

            data = call_gemini(NEWS_PROMPT, article_payload, expect_json=True)
            if not data:
                continue

            seen_set.add(link)
            state["seen"].append(link)

            if data.get("skip"):
                continue

            card_headline = data.get("card_headline", title)
            badge = data.get("badge", "පුවත්")
            fb_post = data.get("facebook_post", "")

            # 1. Send Branded NewsLK Card + Caption
            render_card_png(browser, card_headline, badge, image_url, TEMP_CARD_PATH, theme="news")
            send_telegram_photo(NEWS_CHAT_ID, TEMP_CARD_PATH, f"📰 {card_headline}")
            send_telegram_text(NEWS_CHAT_ID, f"{fb_post}\n\n🔗 Source: {link}")
            if os.path.exists(TEMP_CARD_PATH):
                os.remove(TEMP_CARD_PATH)
            print(f"[NEWSLK SENT] {title[:55]}...")
            sent_news += 1

            # 2. If Hali-worthy & under daily cap, generate HaliLK + Hero Image
            if (
                HALI_CHAT_ID
                and data.get("hali_worthy")
                and state["hali_count_today"] < MAX_HALI_PER_DAY
            ):
                hali_text = call_gemini(HALI_PROMPT, article_payload, expect_json=False)
                if hali_text:
                    if download_hero_image(image_url, TEMP_HERO_PATH):
                        send_telegram_photo(HALI_CHAT_ID, TEMP_HERO_PATH, f"🖼️ Hero Image — {card_headline}")
                        os.remove(TEMP_HERO_PATH)
                    else:
                        render_card_png(browser, card_headline, "HaliLK", None, TEMP_CARD_PATH, theme="hali")
                        send_telegram_photo(HALI_CHAT_ID, TEMP_CARD_PATH, f"🖼️ {card_headline}")
                        os.remove(TEMP_CARD_PATH)

                    send_telegram_text(HALI_CHAT_ID, f"{hali_text}\n\n🔗 Ref: {link}")
                    state["hali_count_today"] += 1
                    print(f"[HALILK SENT] {title[:55]}...")

    print(f"Finished NewsLK: {sent_news} drafts sent.")


def process_cricket_news(state, browser):
    print("\n--- Checking CricketLK News ---")
    seen_set = set(state["seen"])
    sent_cricket = 0

    for feed_url in CRICKET_FEEDS:
        feed = feedparser.parse(feed_url)
        for entry in feed.entries[:MAX_ARTICLES_PER_FEED]:
            link = entry.get("link", "")
            title = entry.get("title", "")
            summary = entry.get("summary", entry.get("description", ""))

            if not link or link in seen_set:
                continue

            rss_img = extract_rss_image(entry)
            image_url, body_text = fetch_article_details(link, fallback_image=rss_img)
            article_payload = f"Title: {title}\nSummary: {summary}\n\nFull Article:\n{body_text}"

            data = call_gemini(CRICKET_PROMPT, article_payload, expect_json=True)
            if not data:
                continue

            seen_set.add(link)
            state["seen"].append(link)

            card_headline = data.get("card_headline", title)
            badge = data.get("badge", "ක්‍රිකට්")
            fb_post = data.get("facebook_post", "")

            render_card_png(
                browser,
                card_headline,
                badge,
                image_url,
                TEMP_CARD_PATH,
                theme="cricket",
                match_text=f"{title} {summary}",
            )
            send_telegram_photo(CRICKET_CHAT_ID, TEMP_CARD_PATH, f"🏏 {card_headline}")
            send_telegram_text(CRICKET_CHAT_ID, f"{fb_post}\n\n🔗 Source: {link}")
            if os.path.exists(TEMP_CARD_PATH):
                os.remove(TEMP_CARD_PATH)
            print(f"[CRICKETLK SENT] {title[:55]}...")
            sent_cricket += 1

    print(f"Finished CricketLK News: {sent_cricket} drafts sent.")


def check_match_player_milestones(match_id, state, browser):
    """Pulls the finished match scorecard and checks career milestones for top performers (any country)."""
    if not CRICKET_API_KEY or not match_id:
        return

    checked_matches = state.setdefault("milestone_checked_matches", [])
    if match_id in checked_matches:
        return

    try:
        sc_url = f"https://api.cricapi.com/v1/match_scorecard?apikey={CRICKET_API_KEY}&id={match_id}"
        sc_resp = requests.get(sc_url, timeout=15).json()
        if sc_resp.get("status") != "success":
            return

        match_data = sc_resp.get("data", {})
        mtype = str(match_data.get("matchType", "")).upper()
        innings_list = match_data.get("scorecard", [])

        # Collect only players who made 30+ runs or took 2+ wickets in this match (saves API hits)
        performers = {}
        for inn in innings_list:
            for bat in inn.get("batting", []):
                p = bat.get("batsman", {})
                if p.get("id") and int(bat.get("r", 0) or 0) >= 30:
                    performers[p["id"]] = p.get("name", "Player")
            for bowl in inn.get("bowling", []):
                p = bowl.get("bowler", {})
                if p.get("id") and int(bowl.get("w", 0) or 0) >= 2:
                    performers[p["id"]] = p.get("name", "Player")

        checked_matches.append(match_id)
        last_stats = state.setdefault("player_last_stats", {})

        # Cap at 8 player checks per finished match to stay safely within 100 free daily hits
        for pid, player_name in list(performers.items())[:8]:
            info_url = f"https://api.cricapi.com/v1/players_info?apikey={CRICKET_API_KEY}&id={pid}"
            p_resp = requests.get(info_url, timeout=15).json()
            if p_resp.get("status") != "success":
                continue

            stats = p_resp.get("data", {}).get("stats", [])
            for st in stats:
                fn = str(st.get("fn", "")).lower()
                st_mtype = str(st.get("matchtype", "")).upper()
                stat_name = str(st.get("stat", "")).lower()
                raw_val = str(st.get("value", "0")).strip()

                if not raw_val.isdigit():
                    continue
                if mtype and st_mtype != mtype:
                    continue

                val = int(raw_val)
                if fn == "batting" and stat_name == "runs":
                    step, label = 1000, "Runs"
                elif fn == "bowling" and stat_name == "wkts":
                    step, label = 50, "Wickets"
                else:
                    continue

                stat_key = f"{pid}:{st_mtype}:{label}"
                prev_val = last_stats.get(stat_key)
                last_stats[stat_key] = val

                if prev_val is None:
                    continue

                milestone = (val // step) * step
                if milestone > 0 and prev_val < milestone <= val:
                    headline = f"{player_name} {st_mtype} {milestone:,} {label} පසු කරයි!"
                    caption_prompt = (
                        "Write an exciting CricketLK Milestone Facebook post (max 90 words) in casual spoken Sinhala "
                        "with natural English cricket terms celebrating this international cricket milestone, plus 1 fan question "
                        "and 3 hashtags (#CricketLK #Cricket #Milestone). Return ONLY the caption text."
                    )
                    caption = call_gemini(
                        caption_prompt,
                        f"Player: {player_name}\nFormat: {st_mtype}\nMilestone: Passed {milestone:,} career {label} (now at {val:,})",
                        expect_json=False,
                    )

                    render_card_png(
                        browser,
                        headline,
                        f"🏆 {st_mtype} MILESTONE",
                        None,
                        TEMP_CARD_PATH,
                        theme="cricket",
                        match_text=player_name,
                    )
                    send_telegram_photo(CRICKET_CHAT_ID, TEMP_CARD_PATH, f"🏆 {headline}")
                    if caption:
                        send_telegram_text(CRICKET_CHAT_ID, caption)
                    if os.path.exists(TEMP_CARD_PATH):
                        os.remove(TEMP_CARD_PATH)
                    print(f"[CRICKETLK GLOBAL MILESTONE SENT] {headline}")
    except Exception as e:
        print(f"Match milestone check error ({match_id}): {e}")


def process_cricket_live_scores(state, browser):
    if not CRICKET_API_KEY:
        return

    now = time.time()
    if now - state.get("last_cricket_api_check", 0) < CRICKET_API_COOLDOWN_SECONDS:
        print("\n--- CricketData API on cooldown (saves free daily hits) ---")
        return

    print("\n--- Checking CricketData.org Live & Recent Scores ---")
    state["last_cricket_api_check"] = now
    seen_set = set(state["seen"])

    try:
        url = f"https://api.cricapi.com/v1/currentMatches?apikey={CRICKET_API_KEY}&offset=0"
        resp = requests.get(url, timeout=15)
        payload = resp.json()
        if payload.get("status") != "success":
            print(f"CricketData API warning: {payload.get('reason', payload)}")
            return
        matches = payload.get("data", [])
    except Exception as e:
        print(f"CricketData API Error: {e}")
        return

    major_teams = {
        "sri lanka", "india", "australia", "england", "pakistan",
        "south africa", "new zealand", "west indies", "bangladesh",
        "afghanistan", "ireland", "zimbabwe",
    }

    sent_scores = 0
    for match in matches:
        match_id = match.get("id", "")
        name = match.get("name", "")
        status = match.get("status", "")
        scores = match.get("score", [])
        teams = [t.lower() for t in match.get("teams", [])]
        match_ended = match.get("matchEnded", False)

        if not match_id or not scores:
            continue

        is_sl = any("sri lanka" in t for t in teams) or "sri lanka" in name.lower()
        # Substring match catches Men's, Women's, U19, and A-teams
        is_major_intl = any(mt in t for t in teams for mt in major_teams)

        # Send BOTH live updates and final results for Sri Lanka & all major international teams
        if not is_sl and not is_major_intl:
            continue

        # Track actual runs/wickets/status so live matches update when play moves
        score_sig = "|".join(f"{s.get('r', 0)}/{s.get('w', 0)}({s.get('o', 0)})" for s in scores)
        score_key = f"score:{match_id}:{status}:{score_sig}"
        if score_key in seen_set:
            continue

        if is_sl:
            badge = "🇱🇰 SRI LANKA LIVE" if not match_ended else "🇱🇰 MATCH RESULT"
        else:
            badge = "🌍 LIVE SCORE" if not match_ended else "🌍 MATCH RESULT"

        # Render 1080x1350 CricketLK Scorecard PNG
        render_scorecard_png(browser, name, status, scores, TEMP_CARD_PATH, badge=badge)

        score_summary = "\n".join(
            f"- {s.get('inning', '')}: {s.get('r', 0)}/{s.get('w', 0)} ({s.get('o', 0)} ov)"
            for s in scores
        )
        caption_prompt = (
            "Write a short, high-energy CricketLK Facebook caption (max 80 words) in casual spoken Sinhala "
            "with natural English cricket terms summarizing this match update, plus 1 sharp tactical/fan question "
            "and 3 hashtags (#CricketLK #SriLankaCricket #Cricket). Return ONLY the caption text."
        )
        caption = call_gemini(
            caption_prompt,
            f"Match: {name}\nStatus: {status}\nScores:\n{score_summary}",
            expect_json=False,
        )

        send_telegram_photo(CRICKET_CHAT_ID, TEMP_CARD_PATH, f"🏏 {name}\n{status}")
        if caption:
            send_telegram_text(CRICKET_CHAT_ID, caption)

        if os.path.exists(TEMP_CARD_PATH):
            os.remove(TEMP_CARD_PATH)

        seen_set.add(score_key)
        state["seen"].append(score_key)
        sent_scores += 1
        print(f"[CRICKETLK SCORECARD SENT] {name}")
        if match_ended:
            check_match_player_milestones(match_id, state, browser)

    print(f"Finished CricketData Scores: {sent_scores} scorecards sent.")


def process_espn_live_scores(state, browser):
    """Zero-limit live cricket score checker via ESPNcricinfo XML (runs every 10 mins)."""
    print("\n--- Checking ESPNcricinfo Live XML (Zero-Limit) ---")
    seen_set = set(state["seen"])
    major_teams = [
        "sri lanka", "india", "australia", "england", "pakistan",
        "south africa", "new zealand", "west indies", "bangladesh",
        "afghanistan", "ireland", "zimbabwe",
    ]

    try:
        feed = feedparser.parse(ESPN_LIVE_XML)
    except Exception as e:
        print(f"ESPN Live XML Error: {e}")
        return

    sent = 0
    for entry in feed.entries:
        title = entry.get("title", "").strip()
        link = entry.get("link", "").strip()
        if not title:
            continue

        lower_title = title.lower()
        is_sl = "sri lanka" in lower_title
        is_major = any(team in lower_title for team in major_teams)
        if not is_sl and not is_major:
            continue

        # Only trigger if there's an actual score (contains a digit) and it changed
        if not any(ch.isdigit() for ch in title):
            continue

        espn_key = f"espn_live:{title}"
        if espn_key in seen_set:
            continue

        badge = "🇱🇰 SRI LANKA LIVE" if is_sl else "🌍 LIVE SCORE"
        caption_prompt = (
            "Write a punchy, high-energy CricketLK Facebook live update (max 70 words) in casual spoken Sinhala "
            "with natural English cricket terms based on this live scoreline, plus 1 sharp tactical/fan question "
            "and 3 hashtags (#CricketLK #SriLankaCricket #Cricket). Return ONLY the caption text."
        )
        caption = call_gemini(caption_prompt, f"Live Scoreline: {title}", expect_json=False)

        render_card_png(
            browser,
            title,
            badge,
            None,
            TEMP_CARD_PATH,
            theme="cricket",
            match_text=title,
        )
        send_telegram_photo(CRICKET_CHAT_ID, TEMP_CARD_PATH, f"🏏 {title}")
        if caption:
            send_telegram_text(CRICKET_CHAT_ID, f"{caption}\n\n🔗 Live: {link}")

        if os.path.exists(TEMP_CARD_PATH):
            os.remove(TEMP_CARD_PATH)

        seen_set.add(espn_key)
        state["seen"].append(espn_key)
        sent += 1
        print(f"[CRICKETLK ESPN LIVE SENT] {title}")

    print(f"Finished ESPN Live XML: {sent} updates sent.")


def main():
    state = load_state()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            process_news_and_hali(state, browser)
            process_cricket_news(state, browser)
            process_espn_live_scores(state, browser)
            process_cricket_live_scores(state, browser)
        finally:
            browser.close()
            save_state(state)


if __name__ == "__main__":
    main()