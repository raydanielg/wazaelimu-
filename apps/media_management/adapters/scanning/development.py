from .base import MalwareScannerAdapter

EICAR_FRAGMENT = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"


class DevelopmentEicarScanner(MalwareScannerAdapter):
    """Development/test scanner recognizing only the standard EICAR fragment.

    This is not production malware scanning. In production the unavailable
    scanner must fail closed until a certified scanner adapter is configured.
    """

    scanner_name = "development-eicar"

    def scan_stream(self, stream):
        found = False
        size = 0
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if EICAR_FRAGMENT in chunk:
                found = True
        return {
            "status": "infected" if found else "clean",
            "result_code": "eicar_test" if found else "clean",
            "bytes_scanned": size,
        }

    def scanner_version(self):
        return "development-1"

    def health_check(self):
        return True


class UnavailableScanner(MalwareScannerAdapter):
    scanner_name = "unavailable"

    def scan_stream(self, stream):
        return {
            "status": "unavailable",
            "result_code": "scanner_not_configured",
            "bytes_scanned": 0,
        }
