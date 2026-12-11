# SPDX-License-Identifier: MIT
"""
tools/floo_sandbox.py

Floo 沙箱执行工具：在隔离的 Floo sandbox 中运行命令或 Python 代码，
不接触本机文件系统。需要环境变量 FLOO_KEY（或 SDK 原生的
FLOO_API_KEY），以及可选依赖 floo-sandbox（pip install "gbase[sandbox]"）。
"""

import asyncio
import logging
import os

from lib.toolkit import tool

logger = logging.getLogger(__name__)


def _run_in_sandbox(command: str, code: str, timeout: int, workdir: str) -> dict:
    # floo-sandbox reads FLOO_API_KEY; accept FLOO_KEY as an alias.
    if not os.environ.get("FLOO_API_KEY") and os.environ.get("FLOO_KEY"):
        os.environ["FLOO_API_KEY"] = os.environ["FLOO_KEY"]

    import floo_sandbox as floo

    app = floo.App.lookup("gbase", create_if_missing=True)
    sandbox = floo.Sandbox.create(
        app=app,
        image=floo.Image.debian_slim(),
        timeout=timeout,
    )
    try:
        args = ("python3", "-c", code) if code else ("sh", "-lc", command)
        process = sandbox.exec(*args, timeout=timeout, workdir=workdir or None)
        stdout = process.stdout.read()
        stderr = process.stderr.read()
        return {
            "returncode": process.wait(),
            "stdout": stdout,
            "stderr": stderr,
        }
    finally:
        sandbox.terminate()


@tool()
async def floo_sandbox_exec(
    command: str = "",
    code: str = "",
    timeout: int = 300,
    workdir: str = "",
    **_kwargs,
) -> dict:
    """在 Floo 隔离沙箱中执行命令或 Python 代码（run code in a Floo sandbox）。

    适合运行不可信代码、一次性脚本或需要干净环境的命令；沙箱用完即销毁，
    不影响本机。需要环境变量 FLOO_KEY。

    Args:
        command: 要在沙箱 Shell 中执行的命令（与 code 二选一）
        code: 要在沙箱中运行的 Python 代码（与 command 二选一，优先于 command）
        timeout: 超时秒数（默认 300，最大 600）
        workdir: 沙箱内工作目录（留空用默认目录）

    Returns:
        执行结果：returncode / stdout / stderr / error
    """
    if not (command and command.strip()) and not (code and code.strip()):
        return {"error": "command 和 code 至少提供一个"}
    if not os.environ.get("FLOO_KEY") and not os.environ.get("FLOO_API_KEY"):
        return {"error": "未设置 FLOO_KEY 环境变量，无法使用 Floo 沙箱"}

    try:
        timeout = int(timeout)
    except (TypeError, ValueError):
        timeout = 300
    timeout = min(max(timeout, 1), 600)

    try:
        # floo-sandbox is synchronous; keep the event loop free.
        return await asyncio.to_thread(
            _run_in_sandbox, command.strip(), code, timeout, workdir.strip()
        )
    except ImportError:
        return {"error": '未安装 floo-sandbox，请运行 pip install "gbase[sandbox]"'}
    except Exception as e:
        logger.warning("Floo 沙箱执行失败: %s", e)
        return {"error": f"Floo 沙箱执行失败: {e}"}
