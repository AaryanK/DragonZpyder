"""Credential-free unit tests. Actual namespace/browser tests use the startup gate."""
import signal
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import dz_runtime

import computer_tool as tool
import namespace_guest as guest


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


if __name__ == "__main__":
    unittest.main()
