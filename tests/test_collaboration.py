"""用隔离项目验证持续接手、既有入口保护与只读边界。"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "接入会话.py"
NAV = "项目信息管理.md"
READER = "本机记录/记录/AI记录/阅读入口.md"


class CollaborationTest(unittest.TestCase):
    """从接入命令验证模板行为，所有 Git 操作只针对临时仓库。"""

    def setUp(self):
        """为每个场景准备独立目录和隔离的 Git 设置。"""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
            self.env.pop(key, None)

    def write(self, name, text):
        """准备虚构正文。"""
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(text.encode("utf-8"))

    def snapshot(self):
        """记录相对路径和原始内容，覆盖分支、索引、未跟踪文件和空目录。"""
        return {p.relative_to(self.root): p.read_bytes() if p.is_file() else None
                for p in self.root.rglob("*")}

    def run_tool(self, *args, success=True):
        """使用实际入口，预览与预期失败时检查工作区和版本库都没有变化。"""
        original = self.snapshot()
        result = subprocess.run([sys.executable, "-B", str(TOOL), str(self.root), *args],
                                capture_output=True, text=True, env=self.env)
        if "--check" in args or not success:
            self.assertEqual(original, self.snapshot())
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def git(self, *args):
        """以隔离身份生成可重复验证的本地历史，不配置远端。"""
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid", *args],
            cwd=self.root, env=self.env, text=True,
        ).strip()

    def commit(self, message):
        """保存当前虚构样本并返回提交编号。"""
        self.git("add", "--all")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def test_shared_only(self):
        """只有共享文档也可接入，重跑不产生第二套资料或重复指引。"""
        self.run_tool("--init", "--check")
        self.run_tool("--init")
        before = self.snapshot()
        self.run_tool("--init")
        self.assertEqual(before, self.snapshot())
        self.assertFalse((self.root / "本机记录").exists())
        self.assertFalse((self.root / "SKILL.md").exists())
        self.assertIn("共享来源", (self.root / NAV).read_text(encoding="utf-8"))

    def test_custom_navigation(self):
        """原有共享网址、其他工作副本、合用正文应保留，只补真正缺失的入口。"""
        self.write(NAV, "[项目当前进度、项目工作计划](<指南/项目 现状.md>)\n")
        self.write("指南/项目 现状.md", "已有分工")
        self.write(READER, "\ufeff优先[共享入口](https://example.invalid/team)\r\n")
        self.write("本机记录/本机记录索引.md", "[另一份共享入口](<../../其他目录/入口.md>)")
        self.write("AGENTS.override.md", "保留原有规范\r\n")
        self.assertNotIn("[共享入口](<", self.run_tool("--check"))
        self.run_tool()
        before = self.snapshot()
        self.run_tool()
        self.assertEqual(before, self.snapshot())
        for name in (READER, "本机记录/本机记录索引.md"):
            data = (self.root / name).read_bytes()
            self.assertNotIn(NAV.encode(), data)
            self.assertIn("会话索引.md".encode(), data)
        self.assertTrue((self.root / READER).read_bytes().startswith(b"\xef\xbb\xbf"))
        self.assertEqual([p.name for p in (self.root / "documents/项目协作").iterdir()], ["重要决策记录.md"])
        self.assertEqual((self.root / "指南/项目 现状.md").read_text(encoding="utf-8"), "已有分工")

    def test_examples_do_not_set_source(self):
        """注释与示例既不能指定 Git 来源，也不能挡住应该补入的链接。"""
        self.write(NAV, "<!--\n共享 Git 引用 `example`\n-->\n~~~text\n共享 Git 引用 `sample`\n~~~")
        self.write(READER, "```md\n[共享入口](https://example.invalid/)\n```\n"
                           "例 `[共享入口](../../../项目信息管理.md)`")
        self.assertIn("未指定共享", self.run_tool("--check"))
        self.run_tool()
        self.assertIn("[共享入口](<../../../项目信息管理.md>)", (self.root / READER).read_text(encoding="utf-8"))

    def test_stale_session_and_dirty_worktree(self):
        """不同的任务分支、旧会话和未提交修改分别核对，忽略私有目录。"""
        self.git("init", "-q")
        self.write(NAV, "共享 Git 引用 `team-docs`\n")
        self.write("规则.md", "新版格式待确认")
        previous = self.commit("原规则")
        self.write("module/README.md", "下月新稿采用新版，存量稿沿用原格式")
        self.write("规则.md", "改版已确认，导出效果待验")
        current = self.commit("新规则")
        self.git("branch", "team-docs")
        self.write("app.py", "# 无关代码")
        self.commit("仅改代码")
        result = self.run_tool("--check", "--last-read", previous)
        self.assertIn("检查范围内的 Markdown 一致", result)
        self.assertIn("module/README.md", result)
        self.assertIn("规则.md", result)
        self.assertNotIn("app.py", result)
        self.git("checkout", "-q", "--detach", previous)
        self.write("指南.md", "已暂存")
        self.git("add", "指南.md")
        self.write("规则.md", "本机待合并")
        self.write("临时说明.md", "未跟踪")
        self.write("本机记录/隐藏一.md", "私有资料")
        self.write("个人/隐藏二.md", "私有资料")
        result = self.run_tool("--check", "--local-dir", "个人")
        for expected in (current[:12], "module/README.md", "指南.md", "临时说明.md", "规则.md"):
            self.assertIn(expected, result)
        self.assertNotIn("隐藏", result)
        self.assertNotIn("本机待合并", result)
        self.assertNotIn("module/README.md", self.run_tool("--check", "--ref", previous))

    def test_unresolved_merge(self):
        """验证带合并冲突的副本可读，预览不会消除冲突或修改索引。"""
        self.git("init", "-q")
        self.write(NAV, "待确定来源")
        self.write("文案.md", "未确认")
        base = self.commit("原稿")
        self.write("文案.md", "工作区稿件")
        self.commit("本地稿")
        self.git("branch", "task")
        self.git("checkout", "-q", "--detach", base)
        self.write("文案.md", "协作稿件")
        shared = self.commit("确认变更")
        self.git("update-ref", "refs/remotes/origin/team-docs", shared)
        self.git("checkout", "-q", "task")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("merge", "--no-edit", shared)
        result = self.run_tool("--check", "--ref", "origin/team-docs", "--last-read", base)
        self.assertIn("UU 文案.md", result)
        self.assertIn(shared[:12], result)
        self.assertTrue(self.git("ls-files", "--unmerged"))

    def test_missing_or_invalid_source(self):
        """无网络对象或参数错误只报告缺口，拒绝隐式写入。"""
        self.write(NAV, "项目说明")
        self.run_tool("--ref", "unknown", success=False)
        self.run_tool("--ref", "", success=False)
        report = self.run_tool("--check", "--ref", "unknown", success=False)
        self.assertIn("共享版本未核实", report)
        self.assertIn("拟补导航", report)
        self.git("init", "-q")
        self.commit("基线")
        self.run_tool("--check", "--ref", "unknown", success=False)
        self.run_tool("--check", "--ref=--all", success=False)
        self.run_tool("--check", "--last-read", "HEAD", success=False)
        self.write(NAV, "共享 Git 引用 `one`\n共享 Git 引用 `two`")
        self.run_tool("--check", success=False)
