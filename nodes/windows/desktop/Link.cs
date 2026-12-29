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
                    Func<string,bool> confirm, Action<string> update, bool testing=false) {
            if (!Private(ip) && !(testing && ip.Equals(IPAddress.Loopback))) throw new ArgumentException();
            identity=self; node=provide; address=ip;
            destination=node?local:service;
            approve=confirm; notify=update;
            listener=new TcpListener(node?address:IPAddress.Loopback,node?service:local);
            listener.ExclusiveAddressUse=true;
            listener.Start(3);
            loop=Task.Run((Action)Serve);
        }

        TcpClient Dial(IPAddress ip,int port) {
            var tcp=new TcpClient();
            try {
                var task=tcp.ConnectAsync(ip,port);
                if (!task.Wait(5000)) throw new TimeoutException();
                return tcp;
            } catch {tcp.Close();throw;}
        }
        public void Check() {
            if(node || ready) throw new InvalidOperationException();
            using(var tcp=Dial(address,destination))
            using(stop.Token.Register(tcp.Close)) {
                tcp.ReceiveTimeout=tcp.SendTimeout=90000;
                using(var ssl=identity.Secure(tcp.GetStream(),false,approve)) {
                    ssl.WriteByte(1);
                    if(ssl.ReadByte()!=1) throw new AuthenticationException();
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
            if (node && !(Private(source) || (source.Equals(IPAddress.Loopback) && address.Equals(source)))) return;
            incoming.NoDelay=true;
            if (node) {
                incoming.ReceiveTimeout=incoming.SendTimeout=identity.Peer.Length==0 ? 90000:10000;
                using (var ssl=identity.Secure(incoming.GetStream(),true,approve)) {
                    int cmd=ssl.ReadByte();
                    if(cmd==1) {ssl.WriteByte(1); notify("配对成功，等待计算任务"); return;}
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
                using (var remote=Dial(address,destination))
                using (stop.Token.Register(remote.Close)) {
                    remote.NoDelay=true;
                    remote.ReceiveTimeout=remote.SendTimeout=10000;
                    using (var ssl=identity.Secure(remote.GetStream(),false,approve)) {
                        ssl.WriteByte(2);
                        if(ssl.ReadByte()!=2) throw new AuthenticationException();
                        notify("已连接笔记本 CPU");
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
                    using(stop.Token.Register(tcp.Close)) Session(tcp);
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
