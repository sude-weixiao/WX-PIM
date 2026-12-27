"""只读比较本地已有的 Git 版本和工作区，列出需要重新查阅的共享文档。"""

import os
import re
import subprocess
from pathlib import Path

from 协作入口 import markdown_body


def declared_ref(nav: Path) -> str:
    """只认总入口中独立的一行共享引用，不从示例、网址或自然语言推断分支。"""
    if not nav.is_file():
        return ""
    body = markdown_body(nav.read_text(encoding="utf-8-sig"))
    refs = set(re.findall(r"^[ \t]*(?:- )?共享 Git 引用[ \t：:]+`([^`\n]+)`[ \t]*$", body, re.M))
    if len(refs) > 1:
        raise ValueError("总入口存在多个共享 Git 引用，请核实本次适用的来源。")
    return next(iter(refs), "")


def read_git(project: Path, *args: str) -> bytes:
    """禁用可选索引写入和缺失对象的自动获取，不向输出转存 Git 错误详情。"""
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    # 从其他仓库的命令环境调用时，也以指定的工作副本及其自身索引为准。
    for key in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY"):
        env.pop(key, None)
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
            cwd=project, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
        )
    except FileNotFoundError as error:
        raise ValueError("未找到 Git，请按项目共享入口核对资料。") from error
    except subprocess.CalledProcessError as error:
        raise ValueError("无法在本地读取指定的 Git 来源，请核对仓库、引用、权限与对象是否齐备。") from error
    return result.stdout


def resolve_commit(project: Path, ref: str) -> str:
    """把明确给出的引用或提交固定到本次比较的版本，禁止选项和修订表达式。"""
    if not re.fullmatch(r"[\w][\w./-]*", ref) or ".." in ref:
        raise ValueError("请指定普通 Git 引用或提交编号，不支持网址和修订表达式。")
    commit = read_git(project, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
    return commit.decode("ascii").strip()


def show_changes(label: str, paths: list) -> None:
    """仅列出有差异的文件名，保留含空格的路径并转义控制字符。"""
    if paths:
        print(label, len(paths))
        for raw in sorted(paths):
            print("  ", repr(os.fsdecode(raw)))


def check_versions(project: Path, private: Path, ref: str, last_read: str) -> None:
    """分别核对共享提交、可选的上次阅读版本及本地修改，避免用提交变化代替正文判断。"""
    if not ref:
        if last_read:
            raise ValueError("比较上次阅读版本需要明确共享 Git 引用或 --ref。")
        print("未指定共享 Git 引用，仅预览入口。可用 --ref 指定已获取的共享版本。")
        return
    if not (project / ".git").exists() or read_git(project, "rev-parse", "--show-prefix").strip():
        raise ValueError("版本比较需要 Git 工作副本根目录。其他项目请直接核对共享来源。")
    source = resolve_commit(project, ref)
    head = resolve_commit(project, "HEAD")
    if last_read and not re.fullmatch(r"[0-9a-fA-F]{4,64}", last_read):
        raise ValueError("--last-read 请使用上次阅读时的固定提交编号。")
    previous = resolve_commit(project, last_read) if last_read else None
    print("本地 HEAD", head[:12], "共享引用", ref, source[:12], "（仅本地所见，未联网核实）")
    scope = ("--", ":(glob,icase)**/*.md", ":(exclude,glob,icase)**/本机记录/**",
             ":(exclude,icase,literal)" + private.as_posix())
    pairs = [("当前提交与共享来源", head)]
    if previous:
        pairs.append(("上次阅读的 " + previous[:12] + " 与共享来源", previous))
    for label, revision in pairs:
        changed = read_git(project, "diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=all",
                           "--no-renames", "--name-only", "-z", revision, source, *scope)
        if changed:
            show_changes(label + " 的 Markdown 差异", changed.rstrip(b"\0").split(b"\0"))
        elif revision != source:
            print(label, "提交不同，检查范围内的 Markdown 一致。")
        else:
            print(label, "提交相同。")
    status = read_git(project, "status", "--porcelain=v1", "-z", "--no-renames",
                      "--ignore-submodules=all", "--untracked-files=all", *scope)
    show_changes("本机未提交的 Markdown（含暂存、冲突和未跟踪）", status.split(b"\0")[:-1])
    print("仅比较 .md 文件，无法判断内容是否矛盾。请核对原文、适用范围和实际运行版本。")
