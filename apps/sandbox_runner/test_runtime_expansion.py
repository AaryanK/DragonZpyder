"""Credential-free unit tests. Actual namespace/browser tests use the startup gate."""
import errno
import fcntl
import os
import signal
import subprocess
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import dz_runtime

import computer_tool as tool
import namespace_guest as guest
import namespace_launch as launcher


class RuntimeExpansionTests(unittest.TestCase):
    def test_startup_core_probe_exercises_shell_and_interpreters_without_heavy_imports(self):
        receipts=[Mock(returncode=0),Mock(returncode=0,stdout=b"DZ_APPLICATION_PROBE_PASS\n"),Mock(returncode=0,stdout=b"DZ_SHELL_PROBE_PASS")]
        for full in (False,True):
            with patch.object(tool,"namespace_local_network",return_value=True), patch.object(tool,"session_meta",return_value={"isolation":"railway_linux_namespace_v1"}), patch.object(tool,"clean_env",return_value={}), patch.object(tool,"exec",create=True), patch.object(tool.subprocess,"run",side_effect=receipts) as run:
                tool.offline_probe(full_packages=full)
                self.assertEqual(run.call_count,3)
                app=str(run.call_args_list[1].args[0])
                shell=str(run.call_args_list[2].args[0])
                self.assertIn("socket",app)
                self.assertIn("socket",shell)
                self.assertEqual("import numpy, openpyxl, requests" in app,full)
                self.assertEqual("import numpy, trimesh, manim" in shell,full)
        for index in range(3):
            invalid=list(receipts)
            invalid[index]=Mock(returncode=1,stdout=b"",stderr=b"")
            with patch.object(tool,"namespace_local_network",return_value=True), patch.object(tool,"session_meta",return_value={"isolation":"railway_linux_namespace_v1"}), patch.object(tool,"clean_env",return_value={}), patch.object(tool,"exec",create=True), patch.object(tool.subprocess,"run",side_effect=invalid):
                with self.assertRaises(RuntimeError):
                    tool.offline_probe(full_packages=False)

    def test_shared_path_and_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tool, "STATE", Path(tmp)), patch.object(tool, "session_meta", return_value={"isolation":"railway_linux_namespace_v1"}):
                env=tool.clean_env()
                self.assertEqual(env["PATH"].split(":")[0], "/opt/operly-py/bin")
                self.assertEqual(tool.application_argv("pass")[0], "/opt/operly-py/bin/python")
                self.assertIn("/opt/dz-web/node_modules", env["NODE_PATH"])
                self.assertEqual(env['QT_QPA_PLATFORM'], 'offscreen')

    def test_exit_and_signal_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd=Path(tmp)
            env={"PATH":"/usr/bin:/bin"}
            result=tool.run_process([sys.executable,"-c","raise SystemExit(7)"],cwd=cwd,timeout=3,env=env)
            self.assertEqual(result["exit_code"],7)
            self.assertEqual(result["failure_reason"],"nonzero_exit")
            # Python ignores SIGXFSZ by default; explicitly reset its disposition.
            result=tool.run_process([sys.executable,"-c","import os,signal; signal.signal(signal.SIGXFSZ,signal.SIG_DFL); os.kill(os.getpid(),signal.SIGXFSZ)"],cwd=cwd,timeout=3,env=env)
            self.assertEqual(result["termination_signal"],signal.SIGXFSZ)
            self.assertEqual(result["failure_reason"],"file_size_limit")
            result=tool.run_process([sys.executable,"-c","import time; time.sleep(5)"],cwd=cwd,timeout=1,env=env)
            self.assertTrue(result["timed_out"])
            self.assertEqual(result["failure_reason"],"deadline")

    def test_failure_categories_and_stderr_tail(self):
        examples = {
            "ModuleNotFoundError: No module named 'cadquery'": "python_module_missing",
            "BrowserType.launch: Executable doesn't exist at /cache/chromium": "browser_binary_missing",
            "qt.qpa.xcb: could not connect to display": "headless_display",
            "ImportError: libGL.so.1: cannot open shared object file": "native_library_error",
            "OSError: [Errno 28] No space left on device": "workspace_capacity",
            "TargetClosedError: Target page, context or browser has been closed": "browser_launch_failed",
            "arbitrary failure": "unclassified_nonzero",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for stderr, expected in examples.items():
                with self.subTest(category=expected):
                    r = tool.run_process([sys.executable, "-c", f"import sys; print({stderr!r},file=sys.stderr); sys.exit(1)"],
                                         cwd=Path(tmp), timeout=3, env={"PATH":"/usr/bin:/bin"})
                    self.assertEqual(r["failure_reason"], "nonzero_exit")
                    self.assertEqual(r["failure_category"], expected)
                    self.assertIn(stderr, r["stderr_tail"])
            with patch.object(tool,"MAX_STDIO",32):
                r = tool.run_process([sys.executable,"-c","import sys; sys.stderr.write('x'*10000+'\\nModuleNotFoundError: No module named cadquery'); sys.exit(1)"],
                                     cwd=Path(tmp), timeout=3, env={"PATH":"/usr/bin:/bin"})
                self.assertTrue(r["stderr_truncated"])
                self.assertEqual(r["failure_category"],"python_module_missing")
                self.assertLessEqual(len(r["stderr_tail"]),8192)
                self.assertIn("ModuleNotFoundError",r["stderr_tail"])

    def test_output_head_tail_and_exact_small_output(self):
        out = tool.BoundedOutput(12)
        out.append(b"abcdef")
        out.append(b"ghijkl")
        self.assertEqual(out.result(), ("abcdefghijkl", False, 0))
        out.append(b"mnop")
        text, truncated, omitted = out.result()
        self.assertTrue(truncated)
        self.assertEqual(omitted, 4)
        self.assertTrue(text.startswith("abcdef"))
        self.assertTrue(text.endswith("klmnop"))
        self.assertEqual(len(out.head) + len(out.tail), 12)

    def test_combined_output_budget_stops_on_one_excess_byte(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tool, "MAX_PROCESS_OUTPUT", 65536), patch.object(tool, "MAX_STDIO", 16384):
            result = tool.run_process([sys.executable, "-c", "import os; [(os.write(1,b'x'*4096),os.write(2,b'y'*4096)) for _ in range(1000)]"],
                                      cwd=Path(tmp), timeout=4, env={"PATH": "/usr/bin:/bin"})
            self.assertTrue(result["output_limit_exceeded"])
            self.assertEqual(result["failure_reason"], "output_limit")
            self.assertEqual(result["failure_evidence"], "supervisor_output_budget")
            self.assertIsNone(result["exit_code"])
            self.assertEqual(result["stdout_bytes"] + result["stderr_bytes"], 65537)
            self.assertLess(len(result["stdout"]) + len(result["stderr"]), 33000)

    def test_missing_executable_has_launch_errno_not_a_forged_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = tool.run_process(["/definitely-nonexistent-dz-fixture"], cwd=Path(tmp), timeout=2, env={"PATH": "/usr/bin:/bin"})
            self.assertEqual(result["failure_reason"], "launch_failed")
            self.assertEqual(result["failure_evidence"], "launch_errno")
            self.assertEqual(result["launch_errno"], errno.ENOENT)
            self.assertEqual(result["failure_category"], "command_missing")
            self.assertIsNone(result["process_returncode"])

    def test_framed_control_wait_observes_cancel_without_host_process_group_kill(self):
        reader, writer = os.pipe()
        child = subprocess.Popen([sys.executable,"-c","import time; time.sleep(5)"])
        try:
            os.write(writer, struct.pack(">I", 3) + b"abc" + b"\x01")
            self.assertEqual(struct.unpack(">I", guest.read_exact(reader,4))[0],3)
            self.assertEqual(guest.read_exact(reader,3),b"abc")
            with self.assertRaises(guest.GuestCancelled):
                guest.wait_for_helper(child, 2, control_fd=reader)
        finally:
            child.terminate()
            child.wait(timeout=3)
            os.close(reader)
            os.close(writer)

    def test_control_wait_normal_process_and_bad_frame(self):
        reader, writer = os.pipe()
        try:
            child = subprocess.Popen([sys.executable,"-c","raise SystemExit(17)"])
            self.assertEqual(guest.wait_for_helper(child,2,control_fd=reader),17)
            child = subprocess.Popen([sys.executable,"-c","import time; time.sleep(5)"])
            try:
                os.write(writer,b"bad")
                with self.assertRaises(ValueError):
                    guest.wait_for_helper(child,2,control_fd=reader)
            finally:
                child.terminate()
                child.wait(timeout=3)
        finally:
            os.close(reader)
            os.close(writer)

    def test_memfd_has_exact_nul_args_seals_and_close_on_exec(self):
        fd = launcher.sealed_bwrap_arguments(["--bind", "/synthetic/fixture/with spaces", "/workspace/work"])
        try:
            self.assertFalse(os.get_inheritable(fd))
            self.assertEqual(os.read(fd, 65536), b"--bind\0/synthetic/fixture/with spaces\0/workspace/work\0")
            seals = fcntl.fcntl(fd, launcher.F_GET_SEALS)
            self.assertTrue(seals & launcher.F_SEAL_WRITE)
            with self.assertRaises(OSError):
                os.write(fd, b"no")
        finally:
            os.close(fd)
        with self.assertRaises(ValueError):
            launcher.sealed_bwrap_arguments(["bad\0argument"])

    def test_syntax_diagnostics_are_bounded_advisory_and_do_not_rewrite(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tool, "ROOT", Path(tmp)):
            root = Path(tmp)
            before = tool.diagnostic_snapshot()
            cases = {"bad.py": b"print(\n", "bad.json": b'{"a":}', "bad.sh": b"if true; then\n", "good.py": b"x = 1\n"}
            for name, data in cases.items():
                (root / name).write_bytes(data)
            result = tool.changed_file_diagnostics(before)
            self.assertEqual({d["path"] for d in result["diagnostics"]}, {"/workspace/work/bad.py", "/workspace/work/bad.json", "/workspace/work/bad.sh"})
            self.assertEqual(result["diagnostic_files_checked"], 4)
            self.assertTrue(result["diagnostics_complete"])
            for name, data in cases.items():
                self.assertEqual((root / name).read_bytes(), data)
            (root / "link.py").symlink_to("/etc/passwd")
            with self.assertRaises(OSError):
                tool.diagnostic_source("link.py")

    def test_landlock_unavailable_fails_closed(self):
        with patch.object(tool.ctypes,"CDLL") as library:
            library.return_value.syscall.return_value = -1
            with self.assertRaises(OSError):
                tool.install_namespace_landlock()

    def test_system_chromium_launcher(self):
        browser = Mock()
        with patch.object(dz_runtime.os, "access", return_value=True):
            dz_runtime.launch_chromium(browser)
            kwargs = browser.chromium.launch.call_args.kwargs
            self.assertEqual(kwargs["executable_path"], "/usr/bin/chromium")
            self.assertTrue(kwargs["headless"])
            self.assertIn("--no-zygote", kwargs["args"])
            self.assertIn("--disable-gpu", kwargs["args"])
            dz_runtime.launch_chromium(browser, software_webgl=True)
            kwargs = browser.chromium.launch.call_args.kwargs
            self.assertIn("--use-angle=swiftshader", kwargs["args"])
            self.assertNotIn("--disable-gpu", kwargs["args"])
        with patch.object(dz_runtime.os, "access", return_value=False):
            with self.assertRaises(FileNotFoundError):
                dz_runtime.launch_chromium(browser)

    def test_resource_modes(self):
        with patch.object(guest.resource,"setrlimit") as setter:
            guest.resource_limits(persistent=False)
            self.assertIn(unittest.mock.call(guest.resource.RLIMIT_AS,(2*1024**4,)*2),setter.call_args_list)
            self.assertIn(unittest.mock.call(guest.resource.RLIMIT_DATA,(4*1024**3,)*2),setter.call_args_list)
            self.assertIn(unittest.mock.call(guest.resource.RLIMIT_FSIZE,(256*1024**2,)*2),setter.call_args_list)
        with patch.object(guest.resource,"setrlimit") as setter:
            guest.resource_limits(persistent=True)
            self.assertIn(unittest.mock.call(guest.resource.RLIMIT_FSIZE,(256*1024**2,)*2),setter.call_args_list)

    def test_workspace_initialization_retains_existing_owner_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            root.mkdir(mode=0o700)
            (root / "build.py").write_text("print(42)")
            state = Path(tmp) / "state"
            with patch.object(guest, "ROOT", root), patch.object(guest, "STATE", state):
                guest.initialize_workspace()
            self.assertEqual((root / "build.py").read_text(), "print(42)")
            self.assertTrue(state.is_dir())

    def test_local_network_legacy_denied(self):
        with patch.object(tool,"session_meta",return_value={"isolation":"legacy","localNetwork":True}):
            self.assertFalse(tool.namespace_local_network())


class StagingImportTests(unittest.TestCase):
    def test_create_only_staging_never_overwrites(self):
        import base64, hashlib
        with tempfile.TemporaryDirectory() as tmp, patch.object(tool,"ROOT",Path(tmp)):
            root=Path(tmp)
            payload={"path":"dz-input-fixture.txt","content_base64":base64.b64encode(b"verified").decode(),"create_only":True}
            result=tool.artifact_import(payload)
            self.assertEqual(result["sha256"],hashlib.sha256(b"verified").hexdigest())
            with self.assertRaises(FileExistsError):
                tool.artifact_import({**payload,"content_base64":base64.b64encode(b"changed").decode()})
            self.assertEqual((root/payload["path"]).read_bytes(),b"verified")
            (root/"dz-input-link.txt").symlink_to(root/payload["path"])
            with self.assertRaises((OSError,ValueError)):
                tool.artifact_import({**payload,"path":"dz-input-link.txt"})
            with self.assertRaises(ValueError):
                tool.artifact_import({**payload,"path":"nested/dz-input-file.txt"})


if __name__ == "__main__":
    unittest.main()
