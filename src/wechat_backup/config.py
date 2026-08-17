import os
from pathlib import Path

DEFAULT_CANDIDATE_DIRS = [
    Path.cwd() / "decrypted",
    Path("/Users/liaowenzheng/github/wechat-contacts-exporter/decrypted"),
    Path.home() / "github/wechat-contacts-exporter/decrypted",
    Path.home() / "wechat_backup_data/decrypted",
]

def find_default_decrypted_dir(user_specified: str | None = None) -> Path:
    """
    Auto-detect the path to decrypted WeChat databases.
    """
    if user_specified:
        p = Path(user_specified).expanduser().resolve()
        if p.exists() and p.is_dir():
            return p
        raise FileNotFoundError(f"指定的解密資料夾路徑不存在: {user_specified}")

    env_dir = os.environ.get("WECHAT_DECRYPTED_DIR")
    if env_dir:
        p = Path(env_dir).expanduser().resolve()
        if p.exists() and p.is_dir():
            return p

    for candidate in DEFAULT_CANDIDATE_DIRS:
        if candidate.exists() and candidate.is_dir():
            # Check if contact or message directory exists inside
            if (candidate / "contact").exists() or (candidate / "message").exists():
                return candidate.resolve()

    # Fallback to local ./decrypted if nothing found yet
    return (Path.cwd() / "decrypted").resolve()
