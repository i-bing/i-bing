import os
import pathlib
import re
from github import Auth, Github

ROOT = pathlib.Path(__file__).parent.resolve()
USERNAME = "i-bing"
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
TITLE_MAX_LEN = 42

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


def replace_chunk(content: str, marker: str, chunk: str, inline: bool = False) -> str:
    pattern = re.compile(
        r"<!-- {} starts -->.*<!-- {} ends -->".format(re.escape(marker), re.escape(marker)),
        re.DOTALL,
    )
    if not inline:
        chunk = f"\n{chunk}\n"
    replacement = f"<!-- {marker} starts -->{chunk}<!-- {marker} ends -->"
    return pattern.sub(replacement, content)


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


def fetch_releases_and_stats():
    gh = get_client()
    user = gh.get_user(USERNAME)

    total_stars = 0
    total_forks = 0
    releases = []

    for repo in user.get_repos(type="owner"):
        if repo.private:
            continue
        if not repo.fork:
            total_stars += repo.stargazers_count
            total_forks += repo.forks_count
        else:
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

    stats = {
        "followers": user.followers,
        "stars": total_stars,
        "forks": total_forks,
    }
    return unique_releases[:6], stats


if __name__ == "__main__":
    readme_path = ROOT / "README.md"
    readme_text = readme_path.read_text(encoding="utf-8")

    try:
        releases, stats = fetch_releases_and_stats()
        if releases:
            rel_md = "<br>".join(
                f"• [{r['repo']} {r['release']}]({r['url']}) - {r['published_at']}"
                for r in releases
            )
            readme_text = replace_chunk(readme_text, "recent_releases", rel_md)

        stats_md = f"{stats['followers']:,} followers, {stats['stars']:,} stars, {stats['forks']:,} forks"
        readme_text = replace_chunk(readme_text, "github_stats", stats_md, inline=True)
        readme_path.write_text(readme_text, encoding="utf-8")
    except Exception as err:
        print(f"Failed updating README: {err}")
