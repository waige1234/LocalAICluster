using System;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Diagnostics;
using System.Reflection;
using System.Threading;
using System.Runtime.InteropServices;
using System.ComponentModel;

namespace LocalAICluster {
    sealed partial class Worker : IDisposable {
        [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr CreateJobObject(IntPtr attributes, string name);
        [DllImport("kernel32.dll", SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr job, IntPtr proc);
        [DllImport("kernel32.dll", SetLastError=true)] static extern bool SetInformationJobObject(IntPtr job,int cls,IntPtr info,int length);
        [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
        [DllImport("kernel32.dll")] static extern bool IsProcessorFeaturePresent(uint feature);
        [StructLayout(LayoutKind.Sequential)]
        struct Limits {
            public long ProcessTime, JobTime;
            public uint Flags;
            public UIntPtr MinSet, MaxSet;
            public uint Processes;
            public UIntPtr Affinity;
            public uint Priority, Scheduling;
            public ulong ReadOps, WriteOps, OtherOps, ReadBytes, WriteBytes, OtherBytes;
            public UIntPtr ProcessMemory, JobMemory, PeakProcess, PeakJob;
        }

        IntPtr job;
        Process process;
        string dir, path;
        public readonly int Port;
        public bool Alive { get { return process!=null && !process.HasExited; } }
        public long Memory { get { if (!Alive) return 0; process.Refresh(); return process.WorkingSet64 >> 20; } }

        public static int FreePort() {
            var listener = new TcpListener(IPAddress.Loopback,0);
            listener.Start();
            try { return ((IPEndPoint)listener.LocalEndpoint).Port; } finally { listener.Stop(); }
        }
        static byte[] Exact(Stream stream, int count, byte expected) {
            byte[] buf = new byte[count];
            for (int at=0; at<count;) {
                int size=stream.Read(buf,at,count-at);
                if (size==0) throw new EndOfStreamException();
                at+=size;
            }
            if (BitConverter.ToUInt64(buf,0)!=expected || (expected==4 && BitConverter.ToUInt32(buf,8)!=1))
                throw new InvalidDataException("节点协议版本不符。");
            return buf;
        }
        public static void Probe(int port) {
            using (var tcp = new TcpClient()) {
                tcp.ReceiveTimeout=6000; tcp.SendTimeout=6000;
                tcp.Connect(IPAddress.Loopback,port);
                var channel=tcp.GetStream();
                var hello=new byte[33]; hello[0]=14; hello[1]=24;
                channel.Write(hello,0,hello.Length);
                var version=Exact(channel,36,28);
                if(version[8]!=12 || version[9]!=0) throw new InvalidDataException("节点协议版本不符。");
                var count=new byte[9]; count[0]=15;
                channel.Write(count,0,count.Length);
                Exact(channel,12,4);
                // Exercise the pinned CPU backend without loading a model. FREE has no response.
                var alloc=new byte[21]; alloc[1]=12;
                BitConverter.GetBytes(65536UL).CopyTo(alloc,13);
                channel.Write(alloc,0,alloc.Length);
                var buffer=Exact(channel,24,16);
                if(BitConverter.ToUInt64(buffer,8)==0 || BitConverter.ToUInt64(buffer,16)<65536)
                    throw new InvalidDataException("无法分配测试缓冲区。");
                var release=new byte[17]; release[0]=4; release[1]=8;
                Array.Copy(buffer,8,release,9,8);
                channel.Write(release,0,release.Length);
                channel.Write(count,0,count.Length);
                Exact(channel,12,4);
            }
        }
        public Worker(string root,int threads,int memoryMiB) {
            if (!Environment.Is64BitProcess || !IsProcessorFeaturePresent(38))
                throw new InvalidOperationException("需要支持 SSE4.2 的 Windows x64 电脑。");
            if (threads<1 || threads>Capacity.Cores || memoryMiB<512) throw new ArgumentException();
            this.threads=threads; memory=memoryMiB; home=root;
            Port=FreePort();
            try {
                dir=Path.Combine(root,"run-"+Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(dir);
                path=Path.Combine(dir,"LocalAICluster.CPU.exe");
                using(var input=Assembly.GetExecutingAssembly().GetManifestResourceStream("CPU"))
                using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                    input.CopyTo(file);
                job=CreateJobObject(IntPtr.Zero,null);
                var lim=new Limits { Flags=0x2000 | 0x200 | 8, Processes=2,
                    JobMemory=(UIntPtr)((ulong)memoryMiB<<20) };
                int size=Marshal.SizeOf(lim);
                IntPtr data=Marshal.AllocHGlobal(size);
                try {
                    Marshal.StructureToPtr(lim,data,false);
                    if (job==IntPtr.Zero || !SetInformationJobObject(job,9,data,size))
                        throw new Win32Exception();
                } finally { Marshal.FreeHGlobal(data); }
                var start=new ProcessStartInfo(path,"-H 127.0.0.1 -p "+Port+" -t "+threads+" -d CPU") {
                    CreateNoWindow=true, UseShellExecute=false, WorkingDirectory=dir
                };
                start.EnvironmentVariables["GGML_RPC_NO_COMM"]="1";
                process=Process.Start(start);
                if (!AssignProcessToJobObject(job,process.Handle)) throw new Win32Exception();
                var sw=Stopwatch.StartNew();
                while (Alive && sw.ElapsedMilliseconds<12000) {
                    try { Probe(Port); if (Alive) return; }
                    catch (SocketException) { Thread.Sleep(100); }
                }
                throw new InvalidOperationException("计算进程启动失败。请检查 CPU 支持和内存上限。");
            } catch { Dispose(); throw; }
        }
        public void Dispose() {
            if(job!=IntPtr.Zero) { CloseHandle(job); job=IntPtr.Zero; }
            if(process!=null) {
                try { if(!process.WaitForExit(1500)) {process.Kill();process.WaitForExit(1500);} }
                catch(InvalidOperationException) {}
                process.Dispose(); process=null;
            }
            if(path!=null) {
                for(int i=0;i<6;i++) {
                    try { File.Delete(Path.Combine(dir,"LocalAICluster.Task.exe")); File.Delete(path); Directory.Delete(dir,false); break; }
                    catch(IOException) {Thread.Sleep(80);}
                    catch(UnauthorizedAccessException) {Thread.Sleep(80);}
                }
            }
        }
    }
}
