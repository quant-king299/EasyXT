# -*- coding: ascii -*-
"""Read-only trading capability test: no account, market or order APIs.

Windows host: python qmt_ipc_capability_probe.py host
QMT: paste this complete script into the built-in editor and run init.
Both processes must use the same Windows user. Only test-owned artifacts change.
"""
from __future__ import print_function

import json
import os
import sys
import threading
import time
import uuid

SESSION = "easyxt_ipc_probe_v1"
ROOT = os.path.join(os.environ.get("LOCALAPPDATA", ""), SESSION)
REGKEY = r"Software\EasyXT\IPCProbeV1"
PIPE = r"\\.\pipe\easyxt_ipc_probe_v1"
RESULTS = []


def report(channel, state, detail):
    row = {"channel": channel, "state": state, "detail": str(detail)}
    RESULTS.append(row)
    channels = {
        "file": "\u666e\u901a\u6587\u4ef6",
        "filename": "\u6587\u4ef6\u540d/\u76ee\u5f55\u540d",
        "registry": "\u6ce8\u518c\u8868",
        "pipe": "\u547d\u540d\u7ba1\u9053",
        "platform": "\u8fd0\u884c\u73af\u5883",
    }
    states = {
        "VERIFIED": "\u53cc\u5411\u901a\u4fe1\u9a8c\u8bc1\u901a\u8fc7",
        "NOT_VERIFIED": "\u672a\u6536\u5230\u6709\u6548\u56de\u4f20",
        "LOCAL_OK": "\u672c\u5730\u64cd\u4f5c\u5b8c\u6210\uff0c\u7b49\u5f85\u5916\u90e8\u6838\u9a8c",
        "ERROR": "\u64cd\u4f5c\u5931\u8d25",
        "TIMEOUT": "\u64cd\u4f5c\u8d85\u65f6",
        "UNSUPPORTED": "\u9700\u8981Windows\u73af\u5883",
    }
    print("[EasyXT\u901a\u4fe1\u6d4b\u8bd5] {0}\uff1a{1}".format(
        channels.get(channel, channel), states.get(state, state)))
    if state == "ERROR":
        if "Foribdden FileIO" in str(detail) or "Forbidden FileIO" in str(detail):
            explanation = "QMT\u660e\u786e\u62e6\u622a\u6587\u4ef6\u8bfb\u5199"
        elif "WinError 5" in str(detail):
            explanation = "\u8bbf\u95ee\u88ab\u62d2\u7edd\uff0c\u5177\u4f53\u539f\u56e0\u9700\u7ed3\u5408\u73af\u5883\u5224\u65ad"
        else:
            explanation = "\u8bf7\u67e5\u770b\u4e0b\u65b9\u539f\u59cb\u9519\u8bef"
        print("  \u8bf4\u660e\uff1a" + explanation)
        print("  \u539f\u59cb\u9519\u8bef\uff1a" + str(detail))
    # Preserve structured diagnostics without escaping Chinese text.
    print("EASYXT_PROBE " + json.dumps(row, ensure_ascii=False))


def token_ok(token):
    return len(token) == 32 and all(c in "0123456789abcdef" for c in token)


def file_probe():
    with open(os.path.join(ROOT, "challenge.txt"), "r") as handle:
        token = handle.read().strip()
    if not token_ok(token):
        raise ValueError("Invalid challenge")
    with open(os.path.join(ROOT, "ack.txt"), "w") as handle:
        handle.write(token)
    return "challenge read and ack written; host must verify"


def filename_probe():
    candidates = [name[4:] for name in os.listdir(ROOT)
                  if name.startswith("cmd_") and token_ok(name[4:])]
    if len(candidates) != 1:
        raise ValueError("Expected exactly one filename challenge")
    os.mkdir(os.path.join(ROOT, "ack_" + candidates[0]))
    return "directory challenge read and ack directory created; host must verify"


def registry_probe():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGKEY, 0,
                        winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
        token = winreg.QueryValueEx(key, "challenge")[0]
        if not token_ok(token):
            raise ValueError("Invalid registry challenge")
        winreg.SetValueEx(key, "ack", 0, winreg.REG_SZ, token)
    return "registry challenge read and ack written; host must verify"


def pipe_probe():
    # Use the ordinary standard-library AF_PIPE implementation only.
    # No direct native calls, DLL injection or sandbox-hook changes.
    from multiprocessing.connection import Client
    connection = Client(PIPE, family="AF_PIPE", authkey=None)
    try:
        if not connection.poll(2):
            raise RuntimeError("Pipe challenge timeout")
        token = connection.recv_bytes(128).decode("ascii")
        if not token_ok(token):
            raise ValueError("Invalid pipe challenge")
        connection.send_bytes(token.encode("ascii"))
    finally:
        connection.close()
    return "pipe challenge read and ack sent; host must verify"


def run_probe():
    if os.name != "nt":
        report("platform", "UNSUPPORTED", "Windows required; no channels tested")
        return
    for channel, function in [("file", file_probe), ("filename", filename_probe),
                              ("registry", registry_probe), ("pipe", pipe_probe)]:
        outcome = []

        def worker(fn=function, box=outcome):
            try:
                box.append(("LOCAL_OK", fn()))
            except Exception as exc:
                box.append(("ERROR", type(exc).__name__ + ": " + str(exc)))

        thread = threading.Thread(target=worker)
        thread.daemon = True
        thread.start()
        thread.join(3)
        if thread.is_alive():
            report(channel, "TIMEOUT", "Stop strategy after test; no retries")
        else:
            report(channel, *outcome[0])


def init(ContextInfo):
    # One shot, no timers and no trading functions.
    run_probe()


def handlebar(ContextInfo):
    pass


def host():
    if os.name != "nt":
        raise RuntimeError("Host requires Windows")
    import winreg
    from multiprocessing.connection import Listener
    # Exclusive creation prevents confusing this session with an earlier test.
    os.mkdir(ROOT)
    token = uuid.uuid4().hex
    listener = None
    pipe_result = []
    try:
        with open(os.path.join(ROOT, "challenge.txt"), "w") as handle:
            handle.write(token)
        os.mkdir(os.path.join(ROOT, "cmd_" + token))
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGKEY) as key:
            winreg.SetValueEx(key, "challenge", 0, winreg.REG_SZ, token)
            winreg.SetValueEx(key, "ack", 0, winreg.REG_SZ, "")
        listener = Listener(PIPE, family="AF_PIPE", authkey=None)

        def serve():
            try:
                connection = listener.accept()
                try:
                    connection.send_bytes(token.encode("ascii"))
                    if connection.poll(5):
                        pipe_result.append(connection.recv_bytes(128).decode("ascii") == token)
                finally:
                    connection.close()
            except Exception:
                pipe_result.append(False)

        thread = threading.Thread(target=serve)
        thread.daemon = True
        thread.start()
        print("READY: \u5df2\u5c31\u7eea\uff0c\u8bf7\u572860\u79d2\u5185\u8fd0\u884c\u5927QMT\u6d4b\u8bd5\u7b56\u7565\u4e00\u6b21\u3002")
        print("\u4ec5\u6d4b\u8bd5\u672c\u673a\u901a\u4fe1\uff0c\u4e0d\u4e0b\u5355\uff0c\u4e0d\u67e5\u8be2\u8d26\u6237\u3002")
        deadline = time.time() + 60
        verified = set()
        while time.time() < deadline:
            try:
                with open(os.path.join(ROOT, "ack.txt")) as handle:
                    if handle.read() == token:
                        verified.add("file")
            except OSError:
                pass
            if os.path.isdir(os.path.join(ROOT, "ack_" + token)):
                verified.add("filename")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGKEY) as key:
                if winreg.QueryValueEx(key, "ack")[0] == token:
                    verified.add("registry")
            if pipe_result and pipe_result[0]:
                verified.add("pipe")
            if len(verified) == 4:
                break
            time.sleep(0.2)
        for channel in ("file", "filename", "registry", "pipe"):
            report(channel, "VERIFIED" if channel in verified else "NOT_VERIFIED",
                   "challenge/ack matched" if channel in verified else "check QMT log")
    finally:
        if listener is not None:
            listener.close()
        # Remove only exact artifacts owned by this invocation; never recurse.
        for name in ("challenge.txt", "ack.txt"):
            try:
                os.remove(os.path.join(ROOT, name))
            except OSError:
                pass
        for name in ("cmd_" + token, "ack_" + token):
            try:
                os.rmdir(os.path.join(ROOT, name))
            except OSError:
                pass
        try:
            os.rmdir(ROOT)
        except OSError:
            pass
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGKEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, "challenge")
                winreg.DeleteValue(key, "ack")
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REGKEY)
        except OSError:
            pass


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "host":
        host()
    elif len(sys.argv) > 1 and sys.argv[1] == "probe":
        run_probe()
