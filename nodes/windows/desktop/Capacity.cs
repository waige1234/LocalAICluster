using System;
using System.Runtime.InteropServices;

namespace LocalAICluster {
    // Counters describe this PC. An idle fraction is a time average, not a set of dedicated cores.
    sealed class Capacity {
        [StructLayout(LayoutKind.Sequential)]
        struct Memory {
            public uint Size,Load;
            public ulong Total,Free,Commit,CommitFree,Virtual,VirtualFree,Extended;
        }
        [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx(ref Memory info);
        [DllImport("kernel32.dll")] static extern bool GetSystemTimes(out long idle,out long kernel,out long user);
        long previousIdle,previousTime;
        double fraction=-1;
        public static int Cores {get {return Math.Min(512,Environment.ProcessorCount);}}
        public int Total,Free,Commit,Limit,Threads,Reserve;
        public bool Ready {get {return Limit>=512;}}
        public string Activity {
            get {return fraction<0?"正在采样":"空闲 "+fraction.ToString("P0")+"  ≈  "+(fraction*Cores).ToString("0.0")+" 线程";}
        }
        public void Sample() {
            long idle,kernel,user;
            if(GetSystemTimes(out idle,out kernel,out user)) {
                long time=kernel+user, gap=time-previousTime, available=idle-previousIdle;
                if(previousTime>0 && gap>0 && available>=0 && available<=gap) {
                    double current=(double)available/gap;
                    fraction=fraction<0?current:0.6*fraction+0.4*current;
                }
                previousTime=time; previousIdle=idle;
            } else fraction=-1;
            var memory=new Memory{Size=(uint)Marshal.SizeOf(typeof(Memory))};
            if(!GlobalMemoryStatusEx(ref memory)) {Total=Free=Limit=0;return;}
            Plan(Cores,fraction,(int)(memory.Total>>20),(int)(memory.Free>>20),(int)(memory.CommitFree>>20));
        }
        public void Plan(int cores,double idle,int total,int free,int commit) {
            Total=total;Free=free;Commit=commit;
            Reserve=Math.Max(1536,Math.Min(4096,total/10));
            Limit=Math.Max(0,Math.Min(free,commit)-Reserve)/128*128;
            int estimate=idle<0 ? cores/2 : (int)Math.Floor(cores*idle);
            Threads=Math.Max(1,Math.Min(cores-1,estimate));
        }
    }
}
