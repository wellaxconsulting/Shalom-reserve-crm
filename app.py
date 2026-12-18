#!/usr/bin/env python3
"""Run the Shalom Reserve Black Car & Multi-Instrumentalist CRM server."""

from backend.config import Settings
from backend.server import create_server


def main() -> None:
    httpd = create_server()
    host, port = httpd.server_address
    print(f"Shalom Reserve CRM running at http://{host}:{port}")
    print("  Public Black Car Site : /  and  /book-ride")
    print("  Artist EPK & Booking  : /artist  and  /book-music")
    print("  Private CRM & Drivers : /crm")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Shalom Reserve CRM.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
