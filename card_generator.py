import base64
import html
import os

NEWS_PAGE_NAME = "NewsLK"
CRICKET_PAGE_NAME = "CricketLK"
HALI_PAGE_NAME = "HaliLK"
PLAYERS_DIR = os.path.join("assets", "players")


def find_player_cutout_data_uri(text):
    """Checks assets/players/ for any player PNG mentioned in the text."""
    if not os.path.isdir(PLAYERS_DIR):
        return None
    lower_text = text.lower()
    for fname in os.listdir(PLAYERS_DIR):
        if not fname.lower().endswith(".png") or fname.startswith("default"):
            continue
        player_name = os.path.splitext(fname)[0].replace("_", " ").lower()
        if player_name in lower_text:
            path = os.path.join(PLAYERS_DIR, fname)
            with open(path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")
            return f"data:image/png;base64,{encoded}"
    return None


def build_card_html(headline, category_label, image_url, theme="news", player_cutout=None):
    safe_headline = html.escape(headline)
    safe_label = html.escape(category_label)

    if theme == "cricket":
        accent = "#f5b800"
        badge_bg = "#003580"
        page_name = CRICKET_PAGE_NAME
        fallback_bg = "linear-gradient(135deg, #071936 0%, #0d3b66 55%, #081221 100%)"
    elif theme == "hali":
        accent = "#ff9f1c"
        badge_bg = "#2b2d42"
        page_name = HALI_PAGE_NAME
        fallback_bg = "linear-gradient(135deg, #16161a 0%, #242629 55%, #0d0d10 100%)"
    else:
        accent = "#e63946"
        badge_bg = "#e63946"
        page_name = NEWS_PAGE_NAME
        fallback_bg = "linear-gradient(135deg, #1b1b2f 0%, #2c1622 55%, #0f0f17 100%)"

    if image_url:
        bg_css = f"background-image: url('{image_url}'); background-size: cover; background-position: center;"
    else:
        bg_css = f"background: {fallback_bg};"

    cutout_html = ""
    if player_cutout:
        cutout_html = f'<img class="player-cutout" src="{player_cutout}" alt="" />'

    return f"""<!DOCTYPE html>
<html lang="si">
<head>
<meta charset="UTF-8">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Sinhala:wght@600;800&family=Montserrat:wght@700;900&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px;
    height: 1350px;
    overflow: hidden;
    font-family: 'Noto Sans Sinhala', sans-serif;
    color: #ffffff;
  }}
  .card {{
    position: relative;
    width: 1080px;
    height: 1350px;
    {bg_css}
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
  }}
  .overlay {{
    position: absolute;
    inset: 0;
    background: linear-gradient(
      to bottom,
      rgba(0, 0, 0, 0.25) 0%,
      rgba(0, 0, 0, 0.22) 35%,
      rgba(8, 10, 16, 0.86) 68%,
      rgba(8, 10, 16, 0.98) 100%
    );
  }}
  .player-cutout {{
    position: absolute;
    right: -20px;
    bottom: 240px;
    height: 820px;
    object-fit: contain;
    z-index: 1;
    filter: drop-shadow(0 12px 28px rgba(0, 0, 0, 0.85));
  }}
  .top-bar {{
    position: absolute;
    top: 48px;
    left: 56px;
    right: 56px;
    z-index: 2;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .brand-pill {{
    font-family: 'Montserrat', sans-serif;
    font-size: 28px;
    font-weight: 900;
    letter-spacing: 2px;
    background: rgba(0, 0, 0, 0.68);
    border-left: 6px solid {accent};
    padding: 12px 24px;
    border-radius: 6px;
  }}
  .content {{
    position: relative;
    z-index: 2;
    padding: 0 60px 64px 60px;
  }}
  .badge {{
    display: inline-block;
    background: {badge_bg};
    color: #ffffff;
    font-size: 28px;
    font-weight: 800;
    padding: 10px 24px;
    border-radius: 8px;
    margin-bottom: 26px;
  }}
  .headline {{
    font-size: 54px;
    font-weight: 800;
    line-height: 1.38;
    color: #ffffff;
    text-shadow: 0 4px 18px rgba(0, 0, 0, 0.75);
    margin-bottom: 36px;
    word-break: keep-all;
  }}
  .accent-line {{
    width: 140px;
    height: 8px;
    background: {accent};
    border-radius: 4px;
    margin-bottom: 28px;
  }}
  .footer {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 24px;
    color: rgba(255, 255, 255, 0.84);
    font-family: 'Montserrat', 'Noto Sans Sinhala', sans-serif;
  }}
  .swipe {{
    color: {accent};
    font-weight: 700;
  }}
</style>
</head>
<body>
  <div class="card">
    <div class="overlay"></div>
    {cutout_html}
    <div class="top-bar">
      <div class="brand-pill">{page_name}</div>
    </div>
    <div class="content">
      <div class="badge">{safe_label}</div>
      <div class="accent-line"></div>
      <div class="headline">{safe_headline}</div>
      <div class="footer">
        <span>@{page_name.lower()}</span>
        <span class="swipe">සම්පූර්ණ විස්තරය පහතින් 👇</span>
      </div>
    </div>
  </div>
</body>
</html>
"""


def build_scorecard_html(match_name, status, scores_list, badge="MATCH UPDATE"):
    safe_name = html.escape(match_name)
    safe_status = html.escape(status)
    safe_badge = html.escape(badge)

    rows_html = ""
    for sc in scores_list[:4]:
        inning = html.escape(str(sc.get("inning", "")))
        runs = sc.get("r", 0)
        wkts = sc.get("w", 0)
        overs = sc.get("o", 0)
        rows_html += f"""
        <div class="score-row">
          <div class="team-name">{inning}</div>
          <div class="team-score">{runs}/{wkts} <span class="overs">({overs} ov)</span></div>
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="si">
<head>
<meta charset="UTF-8">
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Sinhala:wght@600;800&family=Montserrat:wght@700;900&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px;
    height: 1350px;
    background: linear-gradient(145deg, #06152d 0%, #0b2d5c 50%, #050c1a 100%);
    font-family: 'Montserrat', 'Noto Sans Sinhala', sans-serif;
    color: #ffffff;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    padding: 64px;
  }}
  .top {{ display: flex; justify-content: space-between; align-items: center; }}
  .brand {{ font-size: 32px; font-weight: 900; border-left: 8px solid #f5b800; padding-left: 18px; }}
  .badge {{ background: #f5b800; color: #06152d; font-size: 24px; font-weight: 900; padding: 12px 24px; border-radius: 8px; }}
  .match-title {{ font-size: 46px; font-weight: 900; line-height: 1.3; margin-bottom: 42px; color: #f5b800; }}
  .scores {{ display: flex; flex-direction: column; gap: 24px; margin-bottom: 48px; }}
  .score-row {{
    background: rgba(255, 255, 255, 0.08);
    border: 2px solid rgba(245, 184, 0, 0.35);
    border-radius: 16px;
    padding: 30px 36px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .team-name {{ font-size: 30px; font-weight: 700; max-width: 62%; }}
  .team-score {{ font-size: 44px; font-weight: 900; color: #ffffff; }}
  .overs {{ font-size: 26px; font-weight: 600; color: #f5b800; }}
  .status-box {{
    background: rgba(245, 184, 0, 0.16);
    border-left: 8px solid #f5b800;
    padding: 26px 32px;
    font-size: 30px;
    font-weight: 700;
    border-radius: 8px;
  }}
  .footer {{ display: flex; justify-content: space-between; font-size: 24px; color: rgba(255,255,255,0.75); }}
</style>
</head>
<body>
  <div class="top">
    <div class="brand">{CRICKET_PAGE_NAME}</div>
    <div class="badge">{safe_badge}</div>
  </div>
  <div>
    <div class="match-title">{safe_name}</div>
    <div class="scores">{rows_html}</div>
    <div class="status-box">{safe_status}</div>
  </div>
  <div class="footer">
    <span>@{CRICKET_PAGE_NAME.lower()}</span>
    <span>🏏 Sri Lanka & World Cricket</span>
  </div>
</body>
</html>
"""


def render_card_png(browser, headline, category_label, image_url, output_path, theme="news", match_text=""):
    cutout = find_player_cutout_data_uri(match_text) if theme == "cricket" else None
    html_content = build_card_html(headline, category_label, image_url, theme=theme, player_cutout=cutout)
    page = browser.new_page(viewport={"width": 1080, "height": 1350})
    try:
        page.set_content(html_content, wait_until="networkidle", timeout=20000)
        page.evaluate("() => document.fonts.ready")
        page.screenshot(path=output_path, type="png")
    except Exception:
        page.set_content(
            build_card_html(headline, category_label, None, theme=theme, player_cutout=cutout),
            wait_until="load",
        )
        page.screenshot(path=output_path, type="png")
    finally:
        page.close()


def render_scorecard_png(browser, match_name, status, scores_list, output_path, badge="MATCH UPDATE"):
    html_content = build_scorecard_html(match_name, status, scores_list, badge=badge)
    page = browser.new_page(viewport={"width": 1080, "height": 1350})
    try:
        page.set_content(html_content, wait_until="networkidle", timeout=20000)
        page.evaluate("() => document.fonts.ready")
        page.screenshot(path=output_path, type="png")
    finally:
        page.close()