using System;
using System.Net;
using System.Security.Principal;
using System.Text;
using System.Web;

namespace LowLife {
    // IIS integrated pipeline. Never copy client-supplied identity headers.
    public sealed class Gateway : IHttpHandler {
        public bool IsReusable { get { return true; } }

        static bool Member(WindowsPrincipal user, string variable) {
            var sid = Environment.GetEnvironmentVariable(variable);
            return !String.IsNullOrEmpty(sid) && user.IsInRole(new SecurityIdentifier(sid));
        }

        public void ProcessRequest(HttpContext context) {
            var req = context.Request;
            var res = context.Response;
            res.TrySkipIisCustomErrors = true;
            res.StatusCode = 403;
            var identity = context.User.Identity as WindowsIdentity;
            if (identity == null || !identity.IsAuthenticated || identity.IsAnonymous || !req.IsSecureConnection) return;
            var user = new WindowsPrincipal(identity);
            var role = Member(user,"LL_AGENT_SID") ? "agent" :
                       Member(user,"LL_ADMIN_SID") ? "admin" :
                       Member(user,"LL_APPROVER_SID") ? "approver" :
                       Member(user,"LL_EDITOR_SID") ? "editor" : null;
            if (role == null || (req.HttpMethod != "GET" && req.HttpMethod != "POST")) return;
            if (req.ContentLength > 8388608 || req.Headers["Transfer-Encoding"] != null) return;
            var key = Environment.GetEnvironmentVariable("LL_GATEWAY");
            if (String.IsNullOrEmpty(key)) return;
            var target = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:18765" + req.Url.PathAndQuery);
            target.Proxy = null;
            target.AllowAutoRedirect = false;
            target.Method = req.HttpMethod;
            target.Headers["X-Gateway"] = key;
            target.Headers["X-Principal"] = Convert.ToBase64String(Encoding.UTF8.GetBytes(identity.Name));
            target.Headers["X-Role"] = role;
            if (req.HttpMethod == "POST") {
                if (req.Headers["X-LowLife"] != "1") return;
                var site = req.Headers["Sec-Fetch-Site"];
                if (site != null && site != "same-origin") return;
                target.Headers["X-LowLife"] = "1";
                target.ContentType = req.ContentType;
                target.ContentLength = req.ContentLength;
                using (var stream = target.GetRequestStream()) req.InputStream.CopyTo(stream);
            }
            HttpWebResponse upstream;
            try { upstream = (HttpWebResponse)target.GetResponse(); }
            catch (WebException e) {
                upstream = e.Response as HttpWebResponse;
                if (upstream == null) { res.StatusCode = 502; return; }
            }
            using (upstream) {
                res.StatusCode = (int)upstream.StatusCode;
                res.ContentType = upstream.ContentType;
                foreach (var header in new [] {"Content-Disposition","Content-Security-Policy","Cache-Control","X-Content-Type-Options"})
                    if (upstream.Headers[header] != null) res.AppendHeader(header,upstream.Headers[header]);
                upstream.GetResponseStream().CopyTo(res.OutputStream);
            }
        }
    }
}
