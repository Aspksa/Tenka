import os, subprocess, sys, tempfile, time, unittest, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Launcher(unittest.TestCase):
    def test_entrypoint(self):
        with tempfile.TemporaryDirectory() as d:
            env={**os.environ,"TENKA_DATA_DIR":d,"TENKA_NO_BROWSER":"1","PYTHONIOENCODING":"utf-8"}
            args=["cmd.exe","/d","/c",str(ROOT/"Tenka.bat")] if os.name=="nt" else [sys.executable,str(ROOT/"server.py")]
            p=subprocess.Popen(args,cwd=d,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8")
            import queue,threading
            q=queue.Queue()
            def reader():
                for line in p.stdout:q.put(line)
            t=threading.Thread(target=reader,daemon=True);t.start()
            try:
                url=None;end=time.monotonic()+15
                while time.monotonic()<end:
                    try:line=q.get(timeout=.5)
                    except queue.Empty:continue
                    if "http://127.0.0.1:" in line:url=line.strip().split("http://",1)[1];break
                self.assertIsNotNone(url,"Launcher did not produce local URL")
                with urllib.request.urlopen("http://"+url,timeout=5) as r:self.assertIn(b"TENKA",r.read())
                # A second launch cannot open the same database while the first is running.
                dup=subprocess.run([sys.executable,str(ROOT/"server.py")],env=env,capture_output=True,timeout=10)
                self.assertNotEqual(dup.returncode,0)
            finally:
                if os.name=="nt":subprocess.run(["taskkill","/PID",str(p.pid),"/T","/F"],capture_output=True,timeout=10)
                else:p.terminate()
                p.wait(timeout=10);t.join(timeout=3);p.stdout.close()
