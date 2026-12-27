"""准备 WX-PIM 的共享入口。只从通用模板补缺，绝不从目标项目的个人记录提取共享内容。"""

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import unquote

TEMPLATE = Path(__file__).resolve().parent
NAV = Path("项目信息管理.md")
SHARED = Path("documents/项目协作")
PAGES = ("项目当前进度", "项目工作计划", "重要决策记录")
ENTRY = (
    "开始或恢复工作时，先核对工作副本和未提交改动，有权限时比较最新上游差异，无法核实时说明。"
    "保留双方修改，冲突先协调，不默认拉取、覆盖或推送。"
    "从[项目信息管理](项目信息管理.md)读项目目标、共享进度、计划分工和相关决定。"
    "下列会话补录与索引要求仅在本机记录已启用且有权限时适用，缺少本机资料时按共享文件接续。"
    "确认新方案、纠正事实、调整优先级或结论变化时，即使没有代码改动也按影响更新唯一正文及引用。"
    "收尾从接手者视角复核，私有记录留本机，按授权同步并区分本地保存、提交、共享可见和对方接收。"
    "共享文件不会自动派单或授予操作权限。"
)

CONTINUITY = (
    "按项目约定的共享来源核对上次阅读后的相关变化，另查代码与运行版本。"
    "确认重要结论后核对依据、范围、生效条件、例外和已过时的待办。"
    "影响正在执行的工作时，按当次授权定向通知，必要时核实对方理解和实际执行情况。"
)


def checked_path(root: Path, relative: Path) -> Path:
    """校验所有将访问的相对路径，拒绝目录逃逸、链接、非普通文件及有多个硬链接的目标。"""
    if relative.anchor or ".." in relative.parts or not relative.name:
        raise ValueError(f"请指定项目内相对路径：{relative}")
    path = root / relative
    if path.resolve() != path or any(part.is_symlink() for part in (path, *path.parents) if root in part.parents):
        raise ValueError(f"路径经过链接，请核对实际维护位置：{relative}")
    if path.exists() and (not path.is_file() or path.stat().st_nlink > 1):
        raise ValueError(f"目标不是独立文件：{relative}")
    if not next(parent for parent in path.parents if parent.exists()).is_dir():
        raise ValueError(f"上级路径不是目录：{relative}")
    return path


def add_template(source: Path, target: Path, preview: bool, routes=None) -> None:
    """以独占方式补齐缺失模板。只读预览不创建目录或文件。"""
    if target.exists():
        return
    print("拟新建" if preview else "补建", target)
    if preview:
        return
    data = source.read_bytes()
    if routes:
        text = data.decode("utf-8")
        for title, path in routes.items():
            old = f"../../../../documents/项目协作/{title}.md"
            relative = Path(os.path.relpath(path, target.parent)).as_posix()
            text = text.replace(f"]({old})", f"](<{relative}>)")
        data = text.encode("utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = NamedTemporaryFile(dir=target.parent, delete=False)
    temp = Path(draft.name)
    try:
        with draft:
            draft.write(data)
        try:
            os.link(temp, target)
        except FileExistsError:
            if target.is_symlink() or not target.is_file():
                raise
    finally:
        temp.unlink()


def markdown_body(text: str) -> str:
    """忽略围栏内的命令和示例，避免把演示入口当成项目约定。"""
    lines = []
    fence = ""
    for line in text.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
        elif marker:
            fence = marker[1]
        else:
            lines.append(line)
    return re.sub(r"<!--.*?-->", "", "\n".join(lines), flags=re.S)


def visible_links(text: str) -> str:
    """排除正文中用反引号展示的链接写法。"""
    return re.sub(r"`[^`\n]*`", "", text)


def link_labels(text: str) -> set:
    """提取正文链接的显示文字，忽略图片和行内代码示例。"""
    labels = re.findall(r"(?<!!)\[([^\]\n]+)\](?:\(\s*[^)\s]|\[[^\]\n]*\])", visible_links(text))
    return {name.strip(" *") for label in labels for name in label.split("、")}


def has_shared_entry(text: str) -> bool:
    """识别明确标作共享入口的自定义导航，包括远端页面和其他工作副本。"""
    names = ("共享入口", "共享总入口", "共享项目入口", "项目协作入口", "协作信息入口", "共享来源")
    return any(label.endswith(names) for label in link_labels(text))


def linked_paths(text: str) -> set:
    """提取行内链接的路径部分，用于保留已有标签和锚点。"""
    return {Path(unquote(link.strip("<>").split("#", 1)[0]))
            for link in re.findall(r"\]\((<[^>]+>|[^)]+)\)", visible_links(text))}


def append_links(page: Path, links: dict, heading: str, preview: bool) -> None:
    """锁内重读，按实际相对路径仅追加缺失导航，保留原字节、编码标记和换行。"""
    with page.open("rb" if preview else "r+b") as document:
        if not preview and os.name == "posix":
            from fcntl import LOCK_EX, flock
            flock(document, LOCK_EX)
        text = document.read().decode("utf-8-sig")
        body = markdown_body(text)
        known = linked_paths(body)
        missing = []
        for target in dict.fromkeys(links.values()):
            title = "、".join(key for key, path in links.items() if path == target)
            relative = Path(os.path.relpath(target, page.parent))
            if title == "共享入口" and relative not in known and has_shared_entry(body):
                print("保留已有共享入口，请核对其适用范围。", page.name)
                continue
            if relative not in known:
                missing.append(f"[{title}](<{relative.as_posix()}>)")
                known.add(relative)
        if not missing:
            return
        print("拟补导航" if preview else "补导航", page, *missing)
        if preview:
            return
        newline = "\r\n" if "\r\n" in text else "\n"
        gap = "" if not text else "\n" if text.endswith("\n") else "\n\n"
        prefix = "" if heading in text.splitlines() else heading + "\n\n"
        addition = gap + prefix + " · ".join(missing) + "\n"
        document.write(addition.replace("\n", newline).encode("utf-8"))


def shared_targets(project: Path, folder: Path, overrides: tuple, private: Path) -> dict:
    """解析三类共享正文，可以复用同一个已有文件，禁止引用私有目录。"""
    targets = {}
    nav = checked_path(project, NAV)
    body = markdown_body(nav.read_text(encoding="utf-8-sig")) if nav.is_file() else ""
    labels, known = link_labels(body), linked_paths(body)
    private_parts = tuple(part.casefold() for part in private.parts)
    for title, existing in zip(PAGES, overrides):
        relative = existing or folder / (title + ".md")
        in_private = tuple(part.casefold() for part in relative.parts[:len(private_parts)]) == private_parts
        if (relative.suffix.lower() != ".md" or relative == NAV
                or any(part.startswith(".") or part.casefold() == "本机记录"
                       for part in relative.parts)
                or any(c in relative.as_posix() for c in "\\<>#?%:\n\r|")
                or in_private):
            raise ValueError(f"请使用共享范围内可安全链接的 Markdown 路径：{relative}")
        path = checked_path(project, relative)
        if existing and not path.is_file():
            raise ValueError(f"指定复用的共享正文不存在：{relative}")
        if title in labels and relative not in known:
            print("保留已有同名入口，请核对其维护来源。", title)
            continue
        targets[title] = path
    return targets


def review(project: Path, pages: list, private: Path) -> None:
    """只提示共享入口中可识别的迁移风险，不推断项目事实或修改旧正文。"""
    for path in pages:
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8-sig")
        findings = []
        if re.search(r"(?:WX-PIM|模板|基于|采用)\s*第[一二三四五六七1-7]版|(?:尚未|模板未)初始化|模板尚无", text):
            findings.append("旧版声明或占位")
        if "本机记录/工作/" in text or "先浏览会话索引" in text or "从[AI 阅读入口]" in text:
            findings.append("旧状态来源或阅读顺序")
        if path.name == "项目信息维护.md" and "项目协作" not in text:
            findings.append("需合并共享维护方法")
        if not text.strip() or (path.stem in PAGES and path.read_bytes() == (TEMPLATE / SHARED / path.name).read_bytes()):
            findings.append("正文待填写")
        for link in linked_paths(markdown_body(text)):
            if link.anchor or str(link).startswith(("file:", "codex:")):
                findings.append("绝对路径或私有链接")
                continue
            if ":" in str(link):
                continue
            target = Path(os.path.abspath(path.parent / link))
            if project not in target.parents or (project / private) in target.parents or "本机记录" in link.parts:
                findings.append("私有或项目外链接")
            elif not target.exists():
                findings.append("缺少链接目标")
        if findings:
            print("需核对", path.relative_to(project), "、".join(sorted(set(findings))))
