using System;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Threading;
using System.Windows.Forms;
using System.Drawing;

namespace LocalAICluster {
    class Checks {
        static bool Yes(string code) {return true;}
        static bool Reject(string code) {throw new InvalidOperationException("Unexpected new pairing");}
        static void Log(string s) {}
        static void Closed(int port) {
            using(var tcp=new TcpClient()) {
                try {tcp.Connect(IPAddress.Loopback,port);}
                catch(SocketException) {return;}
                throw new Exception("Listener left open");
            }
        }
        static void Denied(Link link) {
            try {link.Check();}
            catch(AuthenticationException) {return;}
            catch(IOException) {return;}
            throw new Exception("Untrusted peer accepted");
        }
        static void Verify(string root) {
            var src=IPAddress.Parse("100.64.0.1");
            var dst=IPAddress.Parse("100.64.0.2");
            var member=new Routes.Member{Online=true,TailscaleIPs=new[]{dst.ToString()}};
            var status=new Routes.Status{BackendState="Running",TailscaleIPs=new[]{src.ToString()},
                Peer=new System.Collections.Generic.Dictionary<string,Routes.Member>{{"fixture",member}}};
            if(!Routes.MemberOnline(status,src,dst)) throw new Exception("Tailnet route rejected");
            member.Online=false;
            if(Routes.MemberOnline(status,src,dst)) throw new Exception("Offline peer");
            if(Routes.MemberOnline(status,src,IPAddress.Loopback)) throw new Exception("Bad peer");
            var plan=new Capacity();
            plan.Plan(32,1,65536,48000,52000);
            if(plan.Threads!=31 || plan.Limit!=43904) throw new Exception("Large machine");
            plan.Plan(8,0.25,8192,6800,3020);
            if(plan.Threads!=2 || plan.Limit!=1408) throw new Exception("Commit headroom");
            plan.Plan(1,0,4096,1300,1800);
            if(plan.Threads!=1 || plan.Ready) throw new Exception("Low memory");
            plan.Sample();Thread.Sleep(300);plan.Sample();
            Console.WriteLine("Host "+plan.Activity+" free "+plan.Free+" budget "+plan.Limit+" threads "+plan.Threads);
            int service=Worker.FreePort(), host=Worker.FreePort();
            while(service==host) host=Worker.FreePort();
            string a=Path.Combine(root,"node"), b=Path.Combine(root,"desktop");
            int port;
            using(var worker=new Worker(root,2,1024)) {
                port=worker.Port;
                Console.WriteLine("CPU started and HELLO, DEVICE_COUNT, ALLOC and FREE passed");
                using(var node=new Identity(a))
                using(var desktop=new Identity(b)) {
                    foreach(var bad in new[]{IPAddress.Any,IPAddress.Loopback,IPAddress.IPv6Loopback,IPAddress.Parse("203.0.113.7")}) {
                        try {using(var wrong=new Link(node,true,bad,port,service,Yes,Log)) throw new Exception("Bad bind");}
                        catch(ArgumentException) {}
                    }
                    using(var n=new Link(node,true,IPAddress.Loopback,port,service,c=>false,Log,true))
                    using(var d=new Link(desktop,false,IPAddress.Loopback,host,service,Yes,Log,true)) {
                        Denied(d);
                    }
                    if(node.Peer!="" || desktop.Peer!="") throw new Exception("Stored rejected pairing");
                    Console.WriteLine("Invalid addresses and rejected first pair blocked");
                }
                for(int pass=0;pass<2;pass++) {
                    Func<string,bool> accept=Yes;
                    if(pass>0) accept=Reject;
                    using(var node=new Identity(a))
                    using(var desktop=new Identity(b))
                    using(var n=new Link(node,true,IPAddress.Loopback,port,service,accept,Log,true))
                    using(var d=new Link(desktop,false,IPAddress.Loopback,host,service,accept,Log,true)) {
                        d.Check();
                        if(node.Peer!=desktop.Fingerprint || desktop.Peer!=node.Fingerprint) throw new Exception("bad peer");
                        desktop.SaveRoutes(new IPAddress(new byte[]{10,1,2,3}),dst);
                        if(!dst.Equals(desktop.LastRoute(true)) || !Link.Private(desktop.LastRoute(false)))
                            throw new Exception("Route hints");
                        Worker.Probe(host);
                        Worker.Probe(host);
                        if (d.Bytes==0 || n.Bytes==0) throw new Exception("no traffic");
                        Console.WriteLine("TLS RPC pass "+pass);
                    }
                    Closed(service);Closed(host);
                }
                using(var node=new Identity(a))
                using(var other=new Identity(Path.Combine(root,"other")))
                using(var n=new Link(node,true,IPAddress.Loopback,port,service,Reject,Log,true))
                using(var d=new Link(other,false,IPAddress.Loopback,host,service,Yes,Log,true)) {
                    Denied(d);
                    if(other.Peer!="" || node.Peer==other.Fingerprint) throw new Exception("Changed peer");
                }
                using(var node=new Identity(a)) node.Forget();
                using(var node=new Identity(a)) if(node.Peer!="") throw new Exception("Revocation failed");
                Console.WriteLine("Foreign peer denied and pairing revoked");
            }
            Closed(port);
            if(Directory.GetDirectories(root,"run-*").Length!=0) throw new Exception("Worker files left behind");
        }
        static void UI(string root) {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using(var identity=new Identity(Path.Combine(root,"ui")))
            using(var form=new Window(root,identity)) {
                form.StartPosition=FormStartPosition.Manual;
                form.Location=new Point(-5000,-5000);
                form.Show();Application.DoEvents();
                var buttons=form.Controls.OfType<Button>().ToArray();
                buttons.Single(b=>b.Text.Contains("台式机")).PerformClick();
                using(var bitmap=new Bitmap(form.Width,form.Height)) {
                    form.DrawToBitmap(bitmap,new Rectangle(Point.Empty,form.Size));
                    bitmap.Save(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"window.png"));
                }
                buttons.Single(b=>b.Text=="连接并验证").PerformClick();
                var state=form.Controls.OfType<Panel>().SelectMany(p=>p.Controls.OfType<Label>()).Single(l=>l.Text.Contains("有效"));
                var test=buttons.Single(b=>b.Text=="本机自检");
                test.PerformClick();
                for(int i=0;i<400 && !test.Enabled;i++) {Thread.Sleep(50);Application.DoEvents();}
                if(!state.Text.Contains("自检通过")) throw new Exception("GUI self-test failed");
                buttons.Single(b=>b.Text.Contains("提供算力")).PerformClick();
                if(!buttons.Any(b=>b.Text=="启动节点" && b.Enabled)) throw new Exception("Switch failed");
                if(form.Controls.OfType<CheckBox>().Any() || form.Controls.OfType<Panel>().Any(p=>p.Controls.OfType<CheckBox>().Any()))
                    throw new Exception("Unexpected checkboxes");
                var tick=form.Controls.OfType<Panel>().SelectMany(p=>p.Controls.OfType<Button>()).Single();
                var limits=form.Controls.OfType<NumericUpDown>().ToArray();
                if(tick.Text!="手动调整" || limits.Any(v=>v.Enabled)) throw new Exception("Initial auto");
                tick.PerformClick();
                if(!limits.All(v=>v.Enabled)) throw new Exception("Manual editing");
                foreach(var n in limits) n.Value=n.Minimum;
                for(int i=0;i<24;i++) {Thread.Sleep(50);Application.DoEvents();}
                if(limits.Any(n=>n.Value!=n.Minimum)) throw new Exception("Manual changed");
                tick.PerformClick();
                using(var bitmap=new Bitmap(form.Width,form.Height)) {
                    form.DrawToBitmap(bitmap,new Rectangle(Point.Empty,form.Size));
                    bitmap.Save(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"budget.png"));
                }
                test.PerformClick();
                for(int i=0;i<400 && !test.Enabled;i++) {Thread.Sleep(50);Application.DoEvents();}
                if(!state.Text.Contains("自检通过")) throw new Exception("Auto launch failed");
                form.Close();
                Console.WriteLine("Form mode switch, input validation and CPU self-test passed");
            }
        }
        [STAThread]
        static int Main() {
            Console.OutputEncoding=System.Text.Encoding.UTF8;
            var root=Path.Combine(Path.GetTempPath(),"LocalAICluster 测试 "+Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(root);
            try {Verify(root);UI(root);Console.WriteLine("PASS");return 0;}
            catch(Exception ex){Console.WriteLine(ex);return 1;}
            finally {Directory.Delete(root,true);}
        }
    }
}
