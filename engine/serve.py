# -*- coding: utf-8 -*-
"""Tiny local static server for BoardTalk (no dependencies)."""
import http.server
import os
import sys
import socketserver

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "web")


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    os.chdir(WEB)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def end_headers(self):
            self.send_header("Cache-Control", "no-cache")
            super().end_headers()

        def log_message(self, fmt, *args):
            pass

    with socketserver.ThreadingTCPServer(("127.0.0.1", port), Handler) as httpd:
        print("BoardTalk: http://127.0.0.1:%d/index.html  (Ctrl+C to stop)" % port)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
