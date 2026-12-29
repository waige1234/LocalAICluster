using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.NetworkInformation;
using System.Web.Script.Serialization;

namespace LocalAICluster {
    static class Routes {
        public static IPAddress TailAddress() {
            return NetworkInterface.GetAllNetworkInterfaces().Where(n=>n.OperationalStatus==OperationalStatus.Up &&
                (n.Name=="Tailscale" || n.Description.StartsWith("Tailscale",StringComparison.OrdinalIgnoreCase)))
                .SelectMany(n=>n.GetIPProperties().UnicastAddresses).Select(u=>u.Address).FirstOrDefault(Link.Tail);
        }
        public static IPAddress Source(IPAddress target) {
            if(target.Equals(IPAddress.Loopback)) return target;
            foreach(var n in NetworkInterface.GetAllNetworkInterfaces().Where(n=>n.OperationalStatus==OperationalStatus.Up)) {
                foreach(var u in n.GetIPProperties().UnicastAddresses) {
                    if(!Link.Private(u.Address) || u.Address.Equals(target) || u.IPv4Mask==null) continue;
                    var mask=u.IPv4Mask.GetAddressBytes();
                    var here=u.Address.GetAddressBytes();
                    var remote=target.GetAddressBytes();
                    if(mask[0]!=0 && Enumerable.Range(0,4).All(i=>(here[i]&mask[i])==(remote[i]&mask[i])))
                        return u.Address;
                }
            }
            return null;
        }

        // Ask only the installed client for membership of a previously pinned peer.
        public class Status {
            public string BackendState {get;set;}
            public string[] TailscaleIPs {get;set;}
            public Dictionary<string,Member> Peer {get;set;}
        }
        public class Member {
            public bool Online {get;set;}
            public string[] TailscaleIPs {get;set;}
        }
        public static bool MemberOnline(Status state,IPAddress source,IPAddress target) {
            return Link.Tail(source) && Link.Tail(target) && !source.Equals(target) &&
                state?.BackendState=="Running" && state.TailscaleIPs?.Contains(source.ToString())==true &&
                state.Peer?.Values.Any(m=>m?.Online==true && m.TailscaleIPs?.Contains(target.ToString())==true)==true;
        }
        public static IPAddress OverlaySource(IPAddress target) {
            var ip=TailAddress();
            if(ip==null || !Link.Tail(target)) return null;
            var file=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles),"Tailscale","tailscale.exe");
            if(!File.Exists(file)) return null;
            using(var tool=Process.Start(new ProcessStartInfo(file,"status --json") {
                UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true
            })) {
                var read=tool.StandardOutput.ReadToEndAsync();
                var drain=tool.StandardError.BaseStream.CopyToAsync(Stream.Null);
                if(!tool.WaitForExit(5000)) {tool.Kill();return null;}
                if(tool.ExitCode!=0 || !read.Wait(1000) || !drain.Wait(1000)) return null;
                var status=new JavaScriptSerializer().Deserialize<Status>(read.Result);
                return MemberOnline(status,ip,target)?ip:null;
            }
        }
        public static byte[] Hints(IPAddress lan,IPAddress tail) {
            byte[] result=new byte[8];
            if(lan!=null && Link.Private(lan)) lan.GetAddressBytes().CopyTo(result,0);
            if(tail!=null && Link.Tail(tail)) tail.GetAddressBytes().CopyTo(result,4);
            return result;
        }
    }
}
