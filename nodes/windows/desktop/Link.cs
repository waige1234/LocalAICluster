using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Threading;
using System.Threading.Tasks;
using System.Security.Authentication;

namespace LocalAICluster {
    sealed class Link : IDisposable {
        public const int Service = 50168, HostPort = 50062;
        readonly Worker worker;
        readonly bool overlay;
        readonly Func<byte[]> hints;
        public IPAddress Address {get {return address;}}
        public static bool Tail(IPAddress ip) {
            var b=ip.GetAddressBytes();
            return b.Length==4 && b[0]==100 && b[1]>=64 && b[1]<=127;
        }
        readonly Identity identity;
        readonly bool node;
        readonly IPAddress address;
        readonly int destination;
        readonly Action<string> notify;
        readonly Func<string,bool> approve;
        readonly TcpListener listener;
        readonly CancellationTokenSource stop = new CancellationTokenSource();
        readonly Task loop;
        volatile bool ready;
        public long Bytes;
        public static bool Private(IPAddress a) {
            byte[] b=a.GetAddressBytes();
            return b.Length==4 && (b[0]==10 || b[0]==172 && b[1]>=16 && b[1]<=31 ||
                b[0]==192 && b[1]==168);
        }
        public Link(Identity self, bool provide, IPAddress ip, int local, int service,
                    Func<string,bool> confirm, Action<string> update, bool testing=false, Worker cpu=null, bool vpn=false, Func<byte[]> advertised=null) {
            worker=cpu;overlay=vpn;hints=advertised??(()=>new byte[8]);
            if(vpn && (!provide || cpu==null || self.Peer.Length==0 || !Tail(ip))) throw new ArgumentException();
            if (!vpn && !Private(ip) && !(!provide && Tail(ip) && self.Peer.Length==64) && !(testing && ip.Equals(IPAddress.Loopback))) throw new ArgumentException();
            identity=self; node=provide; address=ip;
            destination=node?local:service;
            approve=confirm; notify=update;
            listener=new TcpListener(node?address:IPAddress.Loopback,node?service:local);
            listener.ExclusiveAddressUse=true;
            listener.Start(3);
            loop=Task.Run((Action)Serve);
        }

        TcpClient Dial(IPAddress ip,int port,IPAddress source=null) {
            var tcp=new TcpClient();
            try {
                if(source!=null) tcp.Client.Bind(new IPEndPoint(source,0));
                var task=tcp.ConnectAsync(ip,port);
                if (!task.Wait(5000)) throw new TimeoutException();
                return tcp;
            } catch {tcp.Close();throw;}
        }
        TcpClient DialPeer() {
            var lan=Tail(address)?identity.LastRoute(false):address;
            var source=lan==null?null:Routes.Source(lan);
            if(source!=null) {
                try {return Dial(lan,destination,source);}
                catch(Exception ex) when(ex is TimeoutException || ex is SocketException || ex is AggregateException) {}
            }
            var target=Tail(address)?address:identity.LastRoute(true);
            if(target!=null && !stop.IsCancellationRequested) {
                var local=Routes.OverlaySource(target);
                if(local!=null) return Dial(target,destination,local);
            }
            throw new IOException("No paired route");
        }
        public void Check() {
            if(node || ready) throw new InvalidOperationException();
            using(var tcp=DialPeer())
            using(stop.Token.Register(tcp.Close)) {
                tcp.ReceiveTimeout=tcp.SendTimeout=90000;
                using(var ssl=identity.Secure(tcp.GetStream(),false,approve)) {
                    ssl.WriteByte(1);
                    if(ssl.ReadByte()!=1) throw new AuthenticationException();
                    if(!address.Equals(IPAddress.Loopback)) {
                        var buf=new byte[8];
                        int at=0;
                        while(at<8) {
                            int got=ssl.Read(buf,at,8-at);
                            if(got==0) break;
                            at+=got;
                        }
                        var endpoint=((IPEndPoint)tcp.Client.RemoteEndPoint).Address;
                        var lan=new IPAddress(new[]{buf[0],buf[1],buf[2],buf[3]});
                        var tail=new IPAddress(new[]{buf[4],buf[5],buf[6],buf[7]});
                        identity.SaveRoutes(Private(endpoint)?endpoint:lan,Tail(endpoint)?endpoint:tail);
                    }
                    ready=true;
                }
            }
        }
        async Task Copy(Stream from,Stream to) {
            byte[] buffer=new byte[65536];
            int count;
            while((count=await from.ReadAsync(buffer,0,buffer.Length).ConfigureAwait(false))>0) {
                await to.WriteAsync(buffer,0,count).ConfigureAwait(false);
                Interlocked.Add(ref Bytes,count);
            }
        }
        void Transfer(Stream local,Stream remote) {
            var a=Copy(local,remote);
            var b=Copy(remote,local);
            Task.WhenAny(a,b).GetAwaiter().GetResult();
            Observe(a);Observe(b);
        }
        static void Observe(Task task) {
            task.ContinueWith(t => {var ignored=t.Exception;},TaskContinuationOptions.OnlyOnFaulted);
        }
        void Session(TcpClient incoming) {
            var source=((IPEndPoint)incoming.Client.RemoteEndPoint).Address;
            if (node && overlay && !Tail(source)) return;
            if (node && !overlay && !(Private(source) || (source.Equals(IPAddress.Loopback) && address.Equals(source)))) return;
            incoming.NoDelay=true;
            if (node) {
                incoming.ReceiveTimeout=incoming.SendTimeout=identity.Peer.Length==0 ? 90000:10000;
                using (var ssl=identity.Secure(incoming.GetStream(),true,approve)) {
                    int cmd=ssl.ReadByte();
                    if(cmd==1) {ssl.WriteByte(1); if(worker!=null) ssl.Write(hints(),0,8); notify("配对成功，等待计算任务"); return;}
                    if(worker!=null && (cmd==3 || cmd==4)) {
                        incoming.ReceiveTimeout=incoming.SendTimeout=30000;
                        if(cmd==4) notify("执行独立推理 · 首次缓存约 105 MB");
                        worker.Command(ssl,cmd,hints(),stop.Token);
                        if(cmd==4) notify("独立任务完成，等待下一个任务");
                        return;
                    }
                    if(cmd!=2) return;
                    using (var local=Dial(IPAddress.Loopback,destination))
                    using (stop.Token.Register(local.Close)) {
                        local.NoDelay=true;
                        ssl.WriteByte(2);
                        notify("已建立计算连接");
                        Transfer(local.GetStream(),ssl);
                    }
                }
            } else {
                if(!ready || identity.Peer.Length==0) return;
                using (var remote=DialPeer())
                using (stop.Token.Register(remote.Close)) {
                    remote.NoDelay=true;
                    remote.ReceiveTimeout=remote.SendTimeout=10000;
                    using (var ssl=identity.Secure(remote.GetStream(),false,approve)) {
                        ssl.WriteByte(2);
                        if(ssl.ReadByte()!=2) throw new AuthenticationException();
                        notify(Tail(((IPEndPoint)remote.Client.RemoteEndPoint).Address)?"已通过 Tailscale 连接笔记本":"已通过局域网连接笔记本");
                        Transfer(incoming.GetStream(),ssl);
                    }
                }
            }
            notify(node?"节点就绪，等待下一个任务":"本机接口就绪，等待下一个任务");
        }
        void Serve() {
            while(!stop.IsCancellationRequested) {
                try {
                    using(var tcp=listener.AcceptTcpClient())
                    using(stop.Token.Register(tcp.Close)) {
                        if(worker==null) Session(tcp);
                        else if(Monitor.TryEnter(worker.Slot,1500)) {
                            try {Session(tcp);} finally {Monitor.Exit(worker.Slot);}
                        }
                    }
                } catch(Exception e) {
                    if(!stop.IsCancellationRequested) {
                        notify(e is AuthenticationException?"未通过身份核对，已拒绝连接":"连接已断开，可重新连接");
                        Thread.Sleep(200);
                    }
                }
            }
        }
        public void Dispose() {
            stop.Cancel();
            listener.Stop();
            loop.Wait(6500);
        }
    }
}
