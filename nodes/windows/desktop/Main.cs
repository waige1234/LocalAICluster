using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]
[assembly: AssemblyTitle("LocalAICluster Windows 节点")]
[assembly: AssemblyProduct("LocalAICluster")]
[assembly: AssemblyVersion("0.5.0.0")]

namespace LocalAICluster {
    static class Program {
        [STAThread]
        static int Main(string[] args) {
            bool check=args.Length==1 && args[0]=="--self-test";
            try {
                string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "LocalAICluster","Node");
                if(check) { using(var cpu=new Worker(root,2,1024)) Worker.Probe(cpu.Port); return 0; }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Directory.CreateDirectory(root);
                using(var guard=new FileStream(Path.Combine(root,"active.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None))
                using(var identity=new Identity(root))
                using(var window=new Window(root,identity)) Application.Run(window);
                return 0;
            } catch(Exception ex) {
                if(!check) MessageBox.Show("无法打开节点。请确认没有重复启动，当前账户可读写本地配置。\n"+ex.GetType().Name,
                    "LocalAICluster",MessageBoxButtons.OK,MessageBoxIcon.Error);
                return 1;
            }
        }
    }

    sealed class Window : Form {
        readonly Identity identity;
        readonly string root;
        readonly Color navy=Color.FromArgb(20,42,71), blue=Color.FromArgb(24,90,206),
            muted=Color.FromArgb(80,99,125), light=Color.FromArgb(235,241,250);
        readonly Button node,host,start,reset,test;
        readonly Label caption,guide,peer,state,stats;
        readonly ComboBox interfaces;
        readonly TextBox address;
        readonly NumericUpDown threads,cap;
        readonly Capacity capacity=new Capacity();
        readonly Button adjust;
        readonly Label network;
        bool automatic=true;
        Link overlay;
        string adapter;
        bool Running { get { return link!=null || worker!=null; } }
        readonly Label cpuInfo,ramInfo,advice;
        bool ReadyToRun {
            get {return capacity.Ready && cap.Value<=capacity.Limit;}
        }
        readonly System.Windows.Forms.Timer timer=new System.Windows.Forms.Timer();
        bool provide, busy;
        volatile bool stopping;
        int generation;
        Link link;
        Worker worker;

        T Place<T>(T item,Control parent,int x,int y,int w,int h) where T:Control {
            item.SetBounds(x,y,w,h);
            parent.Controls.Add(item);
            return item;
        }
        Label Line(Control parent,string text,int x,int y,int w,int h,Color color,float size=10,bool bold=false) {
            return Place(new Label{Text=text, ForeColor=color, TextAlign=ContentAlignment.MiddleLeft,
                Font=new Font("Microsoft YaHei UI",size,bold?FontStyle.Bold:FontStyle.Regular),AutoEllipsis=true},
                parent,x,y,w,h);
        }
        Button ActionButton(string text,int x,int y,int w,EventHandler handler) {
            var btn=Place(new Button{Text=text,FlatStyle=FlatStyle.Flat,BackColor=light,ForeColor=navy,
                Cursor=Cursors.Hand,UseVisualStyleBackColor=false},this,x,y,w,40);
            btn.FlatAppearance.BorderSize=0;
            btn.Click+=handler;
            return btn;
        }
        public Window(string folder,Identity id) {
            root=folder;identity=id;
            SuspendLayout();
            Text="LocalAICluster  ·  Windows 节点";
            Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            Font=new Font("Microsoft YaHei UI",10);
            BackColor=Color.White;
            StartPosition=FormStartPosition.CenterScreen;
            FormBorderStyle=FormBorderStyle.FixedSingle;
            MaximizeBox=false;
            AutoScaleDimensions=new SizeF(96,96);
            AutoScaleMode=AutoScaleMode.Dpi;
            ClientSize=new Size(604,619);
            var top=Place(new Panel{BackColor=navy},this,0,0,604,87);
            Line(top,"LocalAICluster",24,13,245,37,Color.White,17,true);
            Line(top,"Windows 节点   /   CPU",26,47,255,26,Color.LightSteelBlue);
            Line(top,"本机识别码",332,14,220,26,Color.LightSteelBlue);
            Line(top,Identity.Label(id.Fingerprint),332,38,260,33,Color.White,13,true);
            node=ActionButton("提供算力    ·    笔记本",26,98,272,(s,e)=>Mode(true));
            host=ActionButton("连接节点    ·    台式机",306,98,272,(s,e)=>Mode(false));
            guide=Line(this,"",24,139,560,31,muted);
            caption=Line(this,"",24,172,114,33,navy,10,true);
            interfaces=Place(new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList},this,146,175,430,32);
            address=Place(new TextBox{MaxLength=15},this,146,175,430,32);
            address.Text=id.LastMode=="host"?id.LastAddress:"";
            interfaces.DropDown+=(s,e)=>RefreshAddresses();
            var live=Place(new Panel{BackColor=Color.FromArgb(240,248,248)},this,26,213,552,90);
            cpuInfo=Line(live,"",12,4,355,28,navy,10,true);
            ramInfo=Line(live,"",12,32,527,26,navy);
            advice=Line(live,"",12,58,527,26,muted,9);
            adjust=Place(new Button{Text="手动调整",FlatStyle=FlatStyle.Flat,ForeColor=blue},live,401,4,136,29);
            adjust.FlatAppearance.BorderSize=0;
            adjust.Click+=(s,e)=>{automatic=!automatic;ControlsState();};
            capacity.Sample();
            Line(this,"CPU 线程",24,314,110,30,navy,10,true);
            threads=Place(new NumericUpDown{Minimum=1,Maximum=Capacity.Cores,Value=id.Threads},this,146,316,82,30);
            Line(this,"内存上限  (MiB)",270,314,157,30,navy,10,true);
            cap=Place(new NumericUpDown{Minimum=512,Maximum=Math.Max(512,capacity.Total),Increment=128,Value=512},this,450,316,126,30);
            var card=Place(new Panel{BackColor=Color.FromArgb(244,248,253)},this,26,354,552,110);
            state=Line(card,"",14,9,525,33,blue,11,true);
            peer=Line(card,"",14,44,525,29,navy);
            stats=Line(card,"",14,73,525,29,muted,9);
            start=ActionButton("",26,480,244,StartOrStop);
            start.BackColor=blue;start.ForeColor=Color.White;
            test=ActionButton("本机自检",282,480,142,SelfTest);
            reset=ActionButton("解除配对",436,480,142,(s,e)=>{
                if(MessageBox.Show(this,"仅删除本机记录。下次更换电脑时，也请在另一端解除配对。",
                    "解除配对？",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes) {
                    try {identity.Forget(); Mode(provide);}
                    catch(IOException) {state.Text="未能删除配对记录，请检查账户权限";}
                }
            });
            network=Line(this,"",24,531,555,33,blue,10,true);
            Line(this,"独立任务首次缓存约 105 MB。多机调度请打开主控台。",24,569,463,32,muted,9);
            var licenses=Place(new LinkLabel{Text="软件许可",LinkColor=blue,TextAlign=ContentAlignment.MiddleRight},this,475,569,103,32);
            licenses.LinkClicked+=(s,e)=>Notices();
            cap.ValueChanged+=(s,e)=>{if(!automatic) RefreshState();};
            Mode(id.LastMode!="host");
            timer.Interval=1000;
            timer.Tick+=(s,e)=>{capacity.Sample();RefreshState();};
            timer.Start();
            ResumeLayout(true);
        }
        void Notices() {
            using(var text=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("Notices")))
            using(var box=new Form{Text="LocalAICluster  ·  软件许可",Size=new Size(620,480),StartPosition=FormStartPosition.CenterParent}) {
                box.Controls.Add(new RichTextBox{ReadOnly=true,Text=text.ReadToEnd(),Dock=DockStyle.Fill,BackColor=Color.White});
                box.ShowDialog(this);
            }
        }
        void RefreshAddresses() {
            string selected=interfaces.Text.Length>0 ? interfaces.Text :
                (identity.LastMode=="node"?identity.LastAddress:"");
            interfaces.Items.Clear();
            try {
                foreach(var ip in NetworkInterface.GetAllNetworkInterfaces()
                    .Where(n=>n.OperationalStatus==OperationalStatus.Up)
                    .Select(n=>n.GetIPProperties()).OrderByDescending(n=>n.GatewayAddresses.Count>0)
                    .SelectMany(n=>n.UnicastAddresses).Select(u=>u.Address).Where(Link.Private).Distinct())
                    interfaces.Items.Add(ip.ToString());
            } catch(NetworkInformationException) {}
            if(interfaces.Items.Count>0) interfaces.SelectedIndex=Math.Max(0,interfaces.Items.IndexOf(selected));
        }
        void Mode(bool serve) {
            provide=serve;
            node.BackColor=serve?navy:light; host.BackColor=serve?light:navy;
            node.ForeColor=serve?Color.White:navy; host.ForeColor=serve?navy:Color.White;
            guide.Text=serve?"选择本机局域网地址。配对后自动启用 Tailscale 备用链路。":
                "首次配对使用局域网地址。已配对时可填写 Tailscale 地址。";
            caption.Text=serve?"本机 IPv4":"笔记本 IPv4";
            interfaces.Visible=serve; address.Visible=!serve;
            if(serve) RefreshAddresses();
            state.Text=serve && interfaces.Items.Count==0?"请连接局域网，再展开地址列表刷新":"尚未启动";
            ControlsState();
        }
        void ControlsState() {
            bool idle=!busy && !Running;
            node.Enabled=host.Enabled=interfaces.Enabled=address.Enabled=idle;
            if(!idle) {node.BackColor=provide?Color.LightSteelBlue:light;host.BackColor=provide?light:Color.LightSteelBlue;}
            else {node.BackColor=provide?navy:light;host.BackColor=provide?light:navy;}
            adjust.Enabled=idle && provide;
            adjust.Text=automatic?(idle?"手动调整":"自动分配"):"恢复自动";
            threads.Enabled=cap.Enabled=idle && provide && !automatic;
            reset.Enabled=idle && identity.Peer.Length>0;
            start.Text=Running?(provide?"停止节点":"断开连接"):(provide?"启动节点":"连接并验证");
            RefreshState();
        }
        byte[] Hints() {
            return Routes.Hints(link?.Address,overlay?.Address);
        }
        void RefreshOverlay() {
            network.Text="局域网优先  ·  Tailscale 自动备用  ·  支持联合推理";
            if(!provide || worker==null) return;
            int revision=generation;
            Action<string> update=text=>Post(revision,()=>state.Text=text);
            try {
                var ip=identity.Peer.Length==0?null:Routes.TailAddress();
                if(overlay!=null && !overlay.Address.Equals(ip)) {overlay.Dispose();overlay=null;}
                if(overlay==null && ip!=null)
                    overlay=new Link(identity,true,ip,worker.Port,Link.Service,c=>false,update,
                        cpu:worker,vpn:true,advertised:Hints);
            } catch(Exception) {network.Text="私网连接失败，重试中";}
            try {
                // Follow DHCP on the selected adapter without binding to other networks.
                if(adapter==null) {
                    adapter=NetworkInterface.GetAllNetworkInterfaces().FirstOrDefault(n=>
                        n.OperationalStatus==OperationalStatus.Up &&
                        (n.NetworkInterfaceType==NetworkInterfaceType.Ethernet ||
                         n.NetworkInterfaceType==NetworkInterfaceType.Wireless80211) &&
                        n.GetIPProperties().GatewayAddresses.Count>0 &&
                        n.GetIPProperties().UnicastAddresses.Any(u=>Link.Private(u.Address)))?.Id;
                }
                var lan=NetworkInterface.GetAllNetworkInterfaces()
                    .Where(n=>n.OperationalStatus==OperationalStatus.Up && n.Id==adapter)
                    .SelectMany(n=>n.GetIPProperties().UnicastAddresses).Select(u=>u.Address)
                    .Where(Link.Private).OrderByDescending(a=>a.Equals(link?.Address)).FirstOrDefault();
                if(link!=null && !link.Address.Equals(lan)) {link.Dispose();link=null;}
                if(link==null && lan!=null) {
                    link=new Link(identity,true,lan,worker.Port,Link.Service,code=>Confirm(revision,code),update,
                        cpu:worker,advertised:Hints);
                    if(!interfaces.Items.Contains(lan.ToString())) interfaces.Items.Add(lan.ToString());
                    interfaces.SelectedItem=lan.ToString();
                }
            } catch(Exception) {network.Text="局域网绑定失败，重试中";}
            if(!network.Text.Contains("失败")) network.Text=(link==null?"局域网等待恢复":"局域网优先")+
                (identity.Peer.Length==0?"  ·  配对后自动启用 Tailscale":
                overlay==null?"  ·  等待 Tailscale 上线":"  ·  Tailscale "+overlay.Address+"  ·  联合推理");
        }
        void RefreshState() {
            RefreshOverlay();
            if(worker!=null && !worker.Alive) {End("CPU 进程已退出，请检查内存上限后重试");return;}
            cpuInfo.Text="本机 CPU  "+Capacity.Cores+" 逻辑核   ·   "+capacity.Activity;
            ramInfo.Text="内存 (MiB)   可用 "+capacity.Free+" / "+capacity.Total+"     可提交 "+capacity.Commit+"     预留 "+capacity.Reserve;
            if(!Running && !busy && automatic) {
                threads.Value=Math.Max(1,capacity.Threads);
                cap.Maximum=Math.Max(512,capacity.Total);
                cap.Value=Math.Max(512,capacity.Limit);
            }
            advice.Text=!provide?"以上是台式机资源。远端计算参数由笔记本设置。":
                worker!=null?"下方为当前生效上限，停止再启动时重新分配。":
                !capacity.Ready?"可用内存或提交额度不足，暂缓启动":
                !ReadyToRun?"请把内存调至 "+capacity.Limit+" MiB 以内，或恢复自动分配":
                "建议  "+capacity.Threads+" 线程  ·  "+capacity.Limit+" MiB    启动后固定，停止再启动可更新";
            start.Enabled=!busy && (Running || !provide || ReadyToRun);
            start.BackColor=start.Enabled?blue:light;
            test.Enabled=!busy && !Running && (!provide || ReadyToRun);
            peer.Text="已配对设备      "+Identity.Label(identity.Peer);
            if(!Running) stats.Text="首次连接时，请在两台电脑上分别核对对方的识别码。";
            else {
                string usage=provide?("CPU 进程占用 "+worker.Memory+" MiB"):"本机接口  127.0.0.1:50062";
                stats.Text=usage+"       已传输 "+(((link==null?0:Interlocked.Read(ref link.Bytes))+(overlay==null?0:Interlocked.Read(ref overlay.Bytes)))/1024.0).ToString("0.0")+" KiB";
                var power=SystemInformation.PowerStatus;
                if(provide && power.PowerLineStatus==PowerLineStatus.Offline && power.BatteryLifePercent>=0
                    && power.BatteryLifePercent<=0.20f) End("电量不足，已停止节点。接通电源后可重新启动");
            }
        }
        void SelfTest(object sender,EventArgs e) {
            capacity.Sample();RefreshState();
            if(provide && !ReadyToRun) return;
            busy=true;ControlsState();state.Text="正在本机检查 CPU 节点…";
            int count=provide?(int)threads.Value:1, limit=provide?(int)cap.Value:512;
            int revision=++generation;
            stopping=false;
            Task.Run(()=>{
                string message;
                try {
                    using(var cpu=new Worker(root,count,limit)) Worker.Probe(cpu.Port);
                    message="自检通过，CPU 节点可启动，已正常停止";
                } catch(Exception ex) {message=Failure(ex);}
                Post(revision,()=>{state.Text=message;busy=false;ControlsState();});
            });
        }
        static string Failure(Exception ex) {
            if(ex is InvalidOperationException) return ex.Message;
            if(ex is SocketException && ((SocketException)ex).SocketErrorCode==SocketError.AddressAlreadyInUse)
                return "端口被占用，请检查是否已有节点运行";
            if(ex is System.Security.Authentication.AuthenticationException)
                return "身份核对失败，请检查对端识别码与系统时间";
            return "启动或连接失败，请检查权限、地址和对端状态";
        }
        void Post(int revision,Action action) {
            if(stopping || revision!=generation || !IsHandleCreated) return;
            try {BeginInvoke(new Action(()=>{if(!stopping && revision==generation) action();}));}
            catch(InvalidOperationException) {}
        }
        bool Confirm(int revision,string code) {
            var reply=new TaskCompletionSource<bool>();
            Post(revision,()=>{
                string message="对方识别码    "+code+"\n本机识别码    "+Identity.Label(identity.Fingerprint)+
                    "\n\n请与另一台电脑窗口顶部的本机识别码核对。\n仅在本人发起连接、对方识别码一致时选择“是”。\n两台电脑都需要确认。";
                reply.TrySetResult(MessageBox.Show(this,message,"首次配对   ·   信任这台电脑？",
                    MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes);
            });
            for(int i=0;i<850 && !stopping && generation==revision;i++) if(reply.Task.Wait(100)) return reply.Task.Result;
            return false;
        }
        void StartOrStop(object sender,EventArgs e) {
            if(Running) {End("已停止");return;}
            IPAddress ip;
            string value=(provide?interfaces.Text:address.Text).Trim();
            bool tailOnly=provide && identity.Peer.Length>0 && value.Length==0 && Routes.TailAddress()!=null;
            if(tailOnly) ip=IPAddress.None;
            else if(!IPAddress.TryParse(value,out ip) || value!=ip.ToString() ||
                !(Link.Private(ip) || (!provide && identity.Peer.Length==64 && Link.Tail(ip)))) {
                state.Text="请输入有效的局域网地址或已配对节点的私网地址";return;
            }
            capacity.Sample();RefreshState();
            if(provide && !ReadyToRun) return;
            int revision=++generation;
            stopping=false;
            try {
                int count=(int)threads.Value;
                if(provide) {
                    adapter=NetworkInterface.GetAllNetworkInterfaces().FirstOrDefault(n=>
                        n.GetIPProperties().UnicastAddresses.Any(u=>u.Address.Equals(ip)))?.Id;
                    worker=new Worker(root,count,(int)cap.Value);
                    if(!tailOnly) identity.Settings(true,ip,count);
                    state.Text="节点已启动，等待台式机连接";
                    ControlsState();
                    if(link==null && overlay==null) End("没有可用连接，请检查网卡和端口后重试");
                } else {
                    identity.Settings(false,ip,count);
                    var current=link=new Link(identity,false,ip,Link.HostPort,Link.Service,
                        code=>Confirm(revision,code),text=>Post(revision,()=>state.Text=text));
                    state.Text="正在连接，请留意两端的配对提示…";
                    ControlsState();
                    Task.Run(()=>{
                        try {
                            current.Check();Worker.Probe(Link.HostPort);
                            Post(revision,()=>state.Text="连接验证通过，CPU 节点可用");
                        } catch(Exception ex) {
                            string message=Failure(ex);
                            Post(revision,()=>End(message));
                        }
                    });
                }
            } catch(Exception ex) {if(revision==generation) End(Failure(ex));}
        }
        void End(string message) {
            stopping=true; ++generation;
            if(overlay!=null) {overlay.Dispose();overlay=null;}
            if(link!=null) {link.Dispose();link=null;}
            if(worker!=null) {worker.Dispose();worker=null;}
            ControlsState();state.Text=message;
        }
        protected override void OnFormClosing(FormClosingEventArgs e) {
            if(busy && e.CloseReason==CloseReason.UserClosing) {e.Cancel=true;return;}
            timer.Stop();End("已停止");timer.Dispose();
            base.OnFormClosing(e);
        }
    }
}
