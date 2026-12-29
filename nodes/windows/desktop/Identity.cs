using System;
using System.IO;
using System.Net;
using System.Net.Security;
using System.Security.Authentication;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;

namespace LocalAICluster {
    // Store one identity and one pinned peer per Windows account. Never export a pairing secret.
    sealed class Identity : IDisposable {
        readonly string folder;
        readonly object gate = new object();
        readonly X509Certificate2 certificate;
        string trusted;
        public readonly string Fingerprint;
        public string Peer { get { lock (gate) return trusted; } }
        public string LastMode, LastAddress;
        public int Threads = 2;

        public static string Label(string hash) {
            if (string.IsNullOrEmpty(hash)) return "未配对";
            return hash.Substring(0,4)+"  "+hash.Substring(4,4)+"  "+hash.Substring(8,4)+"  "+hash.Substring(12,4);
        }
        static string Digest(X509Certificate cert) {
            using (var sha = SHA256.Create())
                return BitConverter.ToString(sha.ComputeHash(cert.GetRawCertData())).Replace("-","");
        }
        static byte[] Encode(byte[] input) {
            return ProtectedData.Protect(input, null, DataProtectionScope.CurrentUser);
        }
        byte[] Read(string name) {
            return ProtectedData.Unprotect(File.ReadAllBytes(Path.Combine(folder,name)), null, DataProtectionScope.CurrentUser);
        }
        void Save(string name, byte[] value) {
            string target = Path.Combine(folder,name), temp = target+"."+Guid.NewGuid().ToString("N");
            try {
                File.WriteAllBytes(temp, Encode(value));
                if (File.Exists(target)) File.Replace(temp, target, null);
                else File.Move(temp, target);
            } finally { if (File.Exists(temp)) File.Delete(temp); }
        }
        public Identity(string root) {
            folder = root;
            Directory.CreateDirectory(folder);
            if (!File.Exists(Path.Combine(folder,"identity.bin"))) {
                using (var rsa = RSA.Create(2048)) {
                    var req = new CertificateRequest("CN=LocalAICluster-"+Guid.NewGuid().ToString("N"),
                        rsa, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);
                    req.CertificateExtensions.Add(new X509BasicConstraintsExtension(false,false,0,true));
                    req.CertificateExtensions.Add(new X509KeyUsageExtension(X509KeyUsageFlags.DigitalSignature |
                        X509KeyUsageFlags.KeyEncipherment,true));
                    using (var cert = req.CreateSelfSigned(DateTimeOffset.UtcNow.AddDays(-1), DateTimeOffset.UtcNow.AddYears(5)))
                        Save("identity.bin", cert.Export(X509ContentType.Pfx));
                }
            }
            certificate = new X509Certificate2(Read("identity.bin"), "", X509KeyStorageFlags.UserKeySet);
            Fingerprint = Digest(certificate);
            trusted = File.Exists(Path.Combine(folder,"peer.bin")) ? Encoding.ASCII.GetString(Read("peer.bin")) : "";
            if (File.Exists(Path.Combine(folder,"settings.bin"))) {
                string[] parts = Encoding.ASCII.GetString(Read("settings.bin")).Split('|');
                LastMode=parts[0]; LastAddress=parts[1];
                Threads=Math.Max(1,Math.Min(Capacity.Cores,int.Parse(parts[2])));
            }
        }
        public void Settings(bool provide, IPAddress address, int threads) {
            Save("settings.bin",Encoding.ASCII.GetBytes((provide?"node":"host")+"|"+address+"|"+threads));
        }
        public IPAddress LastRoute(bool tail) {
            try {
                var fields=Encoding.ASCII.GetString(Read("routes-laptop.bin")).Split('|');
                IPAddress ip;
                if(fields.Length==3 && Peer.Length==64 && string.Equals(fields[0],Peer,StringComparison.OrdinalIgnoreCase)
                    && IPAddress.TryParse(fields[tail?2:1],out ip) && (tail?Link.Tail(ip):Link.Private(ip))) return ip;
            } catch(IOException) {} catch(CryptographicException) {}
            return null;
        }
        public void SaveRoutes(IPAddress lan,IPAddress tail) {
            if(Peer.Length!=64) return;
            if(!Link.Private(lan)) lan=LastRoute(false);
            var vpn=Link.Tail(tail)?tail:LastRoute(true);
            Save("routes-laptop.bin",Encoding.ASCII.GetBytes(Peer.ToLowerInvariant()+"|"+lan+"|"+vpn));
        }
        public void Forget() {
            lock (gate) {
                File.Delete(Path.Combine(folder,"peer.bin"));
                File.Delete(Path.Combine(folder,"routes-laptop.bin"));
                trusted="";
            }
        }
        public SslStream Secure(Stream channel, bool provide, Func<string,bool> approve) {
            string candidate = null;
            var ssl = new SslStream(channel,false,(sender,remote,chain,errors) => {
                if (remote == null) return false;
                using (var cert = new X509Certificate2(remote)) {
                    if (DateTime.Now < cert.NotBefore || DateTime.Now > cert.NotAfter) return false;
                }
                candidate = Digest(remote);
                if (candidate == Fingerprint) return false;
                string prior = Peer;
                return prior.Length == 0 ? approve(Label(candidate)) : candidate == prior;
            }, (sender, host, local, remote, issuers) => certificate);
            try {
                if (provide) ssl.AuthenticateAsServer(certificate,true,SslProtocols.Tls12,false);
                else ssl.AuthenticateAsClient("LocalAICluster",new X509CertificateCollection { certificate },SslProtocols.Tls12,false);
                if (!ssl.IsMutuallyAuthenticated || !ssl.IsEncrypted || candidate == null)
                    throw new AuthenticationException();
                // Both endpoints must finish authentication before either records the pin.
                ssl.WriteByte(1);
                if (ssl.ReadByte()!=1) throw new AuthenticationException();
                lock (gate) {
                    if (trusted.Length == 0) {
                        Save("peer.bin", Encoding.ASCII.GetBytes(candidate));
                        trusted=candidate;
                    } else if (trusted != candidate) throw new AuthenticationException();
                }
                return ssl;
            } catch { ssl.Dispose(); throw; }
        }
        public void Dispose() { certificate.Dispose(); }
    }
}
