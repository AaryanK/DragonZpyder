"""Credential-free unit tests. Actual namespace/browser tests use the startup gate."""
import signal
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import computer_tool as tool
import namespace_guest as guest


class RuntimeExpansionTests(unittest.TestCase):
    def test_shared_path_and_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(tool, "STATE", Path(tmp)), patch.object(tool, "session_meta", return_value={"isolation":"railway_linux_namespace_v1"}):
                env=tool.clean_env()
                self.assertEqual(env["PATH"].split(":")[0], "/opt/operly-py/bin")
                self.assertEqual(tool.application_argv("pass")[0], "/opt/operly-py/bin/python")
                self.assertIn("/opt/dz-web/node_modules", env["NODE_PATH"])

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
