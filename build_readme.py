import os
import pathlib
import re
import time
import feedparser
from github import Auth, Github

ROOT = pathlib.Path(__file__).parent.resolve()
USERNAME = "i-bing"
FEED_URL = "https://i-bing.github.io/feed.xml"
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
TITLE_MAX_LEN = 42
POST_MAX_LEN = 48

EMOJI_RE = re.compile(
    "["
    "\U0001F1E0-\U0001F1FF"
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u26FF"
    "\u2700-\u27BF"
    "\uFE0F"
    "\u200D"
    "]+",
    flags=re.UNICODE,
)


def replace_chunk(content: str, marker: str, chunk: str) -> str:
    pattern = re.compile(
        r"<!-- {} starts -->.*<!-- {} ends -->".format(re.escape(marker), re.escape(marker)),
        re.DOTALL,
    )
    return pattern.sub(f"<!-- {marker} starts -->\n{chunk}\n<!-- {marker} ends -->", content)


def strip_emoji(text: str) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", EMOJI_RE.sub("", text)).strip()


def truncate_middle(text: str, max_len: int = TITLE_MAX_LEN) -> str:
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if len(text) <= max_len:
        return text
    keep = max_len - 3
    left = (keep + 1) // 2
    right = keep // 2
    return f"{text[:left]}...{text[-right:]}"


def normalize_release_title(repo_name: str, release) -> str:
    raw = (release.title or "").strip()
    if raw.lower().startswith(repo_name.lower()):
        raw = raw[len(repo_name):].strip(" -·:")
    cleaned = strip_emoji(raw)
    if not cleaned:
        cleaned = strip_emoji(release.tag_name or "").strip()
    return cleaned or "Release"


def get_client() -> Github:
    if TOKEN:
        return Github(auth=Auth.Token(TOKEN))
    return Github()


def fetch_releases():
    gh = get_client()
    user = gh.get_user(USERNAME)
    releases = []

    for repo in user.get_repos(type="owner"):
        if repo.private or repo.fork:
            continue
        try:
            for rel in list(repo.get_releases())[:5]:
                if rel.draft or rel.prerelease:
                    continue
                pub = rel.published_at or rel.created_at
                pub_str = pub.strftime("%Y-%m-%d") if pub else ""
                releases.append(
                    {
                        "repo": repo.name,
                        "release": truncate_middle(normalize_release_title(repo.name, rel)),
                        "url": rel.html_url,
                        "published_at": pub_str,
                    }
                )
        except Exception as exc:
            print(f"Skip releases for {repo.name}: {exc}")

    releases.sort(key=lambda r: r["published_at"], reverse=True)
    seen = set()
    unique_releases = []
    for item in releases:
        if item["repo"] not in seen:
            seen.add(item["repo"])
            unique_releases.append(item)
    return unique_releases[:6]


def truncate_end(text: str, max_len: int = POST_MAX_LEN) -> str:
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if len(text) <= max_len:
        return text
    cut = text[: max_len - 3].rsplit(" ", 1)[0]
    return f"{(cut or text[: max_len - 3]).rstrip(' ,:;.-')}..."


def fetch_posts():
    feed = feedparser.parse(FEED_URL)
    posts = []
    for entry in (feed.entries or [])[:6]:
        title = strip_emoji(entry.get("title", "")).strip()
        url = (entry.get("link") or "").strip()
        if not title or not url:
            continue
        parsed = entry.get("published_parsed") or entry.get("updated_parsed")
        date_str = time.strftime("%Y-%m-%d", parsed) if parsed else ""
        posts.append(
            {
                "title": truncate_end(title, POST_MAX_LEN),
                "url": url,
                "published_at": date_str,
            }
        )
    return posts


if __name__ == "__main__":
    readme_path = ROOT / "README.md"
    readme_text = readme_path.read_text(encoding="utf-8")
    updated = False

    try:
        releases = fetch_releases()
        if releases:
            rel_md = "<br>".join(
                f"• [{r['repo']} {r['release']}]({r['url']}) - {r['published_at']}"
                for r in releases
            )
            readme_text = replace_chunk(readme_text, "recent_releases", rel_md)
            updated = True
    except Exception as err:
        print(f"Failed updating releases: {err}")

    try:
        posts = fetch_posts()
        if posts:
            posts_md = "<br>".join(
                f"• [{p['title']}]({p['url']}) - {p['published_at']}"
                if p["published_at"]
                else f"• [{p['title']}]({p['url']})"
                for p in posts
            )
            readme_text = replace_chunk(readme_text, "recent_posts", posts_md)
            updated = True
    except Exception as err:
        print(f"Failed updating posts: {err}")

    if updated:
        readme_path.write_text(readme_text, encoding="utf-8")
