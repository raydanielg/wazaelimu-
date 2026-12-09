class MalwareScannerAdapter:
    scanner_name = "base"

    def scan_stream(self, stream):
        raise NotImplementedError

    def scanner_version(self):
        return "unknown"

    def health_check(self):
        return False
