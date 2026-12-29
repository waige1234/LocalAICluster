using System;
using System.IO;
using System.Diagnostics;
using System.Reflection;
using System.Security.Cryptography;
using System.Threading;
using System.Threading.Tasks;

namespace LocalAICluster {
    sealed partial class Worker {
        const int ModelBytes=105454432;
        const string Hash="2E8040CEAE7815ABE0DCB3540B9995EAA1FA0D2CA9E797D0A635AE4433C68C2D";
        public readonly object Slot=new object();
        readonly int threads, memory;
        readonly string home;
        static void WriteNumber(Stream s,int n) {
            s.WriteByte((byte)(n>>8)); s.WriteByte((byte)n);
        }
        static byte[] ReadBytes(Stream s,int length) {
            byte[] bytes=new byte[length];
            for(int pos=0;pos<length;) {
                int n=s.Read(bytes,pos,length-pos);
                if(n==0) throw new EndOfStreamException();
                pos+=n;
            }
            return bytes;
        }
        static bool Valid(string file) {
            if(!File.Exists(file) || new FileInfo(file).Length!=ModelBytes) return false;
            using(var stream=File.OpenRead(file))
            using(var sha=SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","")==Hash;
        }
        void Prepare(Stream s) {
            string file=Path.Combine(home,"smol.gguf");
            if(!Valid(file)) {
                s.WriteByte(0);
                string temp=Path.Combine(home,Guid.NewGuid().ToString("N")+".part");
                try {
                    using(var output=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None)) {
                        byte[] buf=new byte[65536];
                        for(int left=ModelBytes;left>0;) {
                            int n=s.Read(buf,0,Math.Min(left,buf.Length));
                            if(n==0) throw new EndOfStreamException();
                            output.Write(buf,0,n);
                            left-=n;
                        }
                    }
                    if(!Valid(temp)) throw new InvalidDataException();
                    if(File.Exists(file)) File.Replace(temp,file,null);
                    else File.Move(temp,file);
                } finally { File.Delete(temp); }
            }
            s.WriteByte(1);
        }
        public void Command(Stream s,int cmd,byte[] addresses,CancellationToken stop) {
            var snapshot=new Capacity();
            snapshot.Sample();
            Thread.Sleep(80);
            snapshot.Sample();
            if(!Alive || !snapshot.Ready) throw new InvalidOperationException();
            int count=Math.Min(threads,snapshot.Threads);
            if(cmd==3) {
                WriteNumber(s,count);
                WriteNumber(s,Math.Min(65535,Math.Min(memory,snapshot.Limit)));
                s.WriteByte(3);
                byte first=ReadBytes(s,1)[0];
                bool requested=first==(byte)'r';
                s.WriteByte(requested?(byte)'R':first);
                for(int i=0;i<2;i++) s.WriteByte(ReadBytes(s,1)[0]);
                var sample=ReadBytes(s,131072);
                s.WriteByte(1);
                s.Write(sample,0,sample.Length);
                if(requested) s.Write(addresses,0,addresses.Length);
                return;
            }
            if(cmd!=4) throw new InvalidDataException();
            Prepare(s);
            byte[] header=ReadBytes(s,3);
            int length=header[0]*256+header[1],steps=header[2];
            if(length<1 || length>4096 || steps<1 || steps>64) throw new InvalidDataException();
            byte[] prompt=ReadBytes(s,length);
            string program=Path.Combine(dir,"LocalAICluster.Task.exe");
            using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("Task"))
            using(var dst=new FileStream(program,FileMode.Create,FileAccess.Write,FileShare.None)) src.CopyTo(dst);
            var options=new ProcessStartInfo(program,count+" "+steps) {
                WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true
            };
            using(var task=Process.Start(options)) {
                try {
                    if(!AssignProcessToJobObject(job,task.Handle)) throw new InvalidOperationException();
                    using(stop.Register(()=>{try{task.Kill();}catch(InvalidOperationException){}}))
                    using(var answer=new MemoryStream()) {
                        var log=task.StandardError.BaseStream.CopyToAsync(Stream.Null);
                        var read=task.StandardOutput.BaseStream.CopyToAsync(answer);
                        using(var input=task.StandardInput.BaseStream) input.Write(prompt,0,length);
                        if(!task.WaitForExit(90000) || task.ExitCode!=0) throw new InvalidDataException();
                        Task.WaitAll(log,read);
                        if(answer.Length<1 || answer.Length>16384) throw new InvalidDataException();
                        WriteNumber(s,(int)answer.Length);
                        answer.WriteTo(s);
                    }
                } finally { if(!task.HasExited) task.Kill(); }
            }
        }
    }
}
