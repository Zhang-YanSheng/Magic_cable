"""Sends each COM-port line to the instruments whose identifier matches."""

import threading


class Router:
    """Splits "IDENTIFIER:payload" lines and relays the payload.

    The GUI thread sets the routing table; the COM-port thread reads it. A lock
    keeps the two from getting in each other's way.
    """

    def __init__(self, log):
        self.log = log
        self.lock = threading.Lock()
        self.routes = {}

    def set_routes(self, routes):
        """Set the routing table: {identifier: [objects that have a relay(payload) method]}."""
        with self.lock:
            self.routes = routes

    def handle_line(self, line):
        """Relay one received line. Called from the COM-port thread."""
        self.log.info("received: %s", line)
        if ":" not in line:
            self.log.warning("ignored: there is no ':' after the identifier")
            return
        separator_position = line.index(":")
        identifier = line[:separator_position].strip()
        payload = line[separator_position + 1:]
        with self.lock:
            targets = self.routes.get(identifier, [])
        if len(targets) == 0:
            self.log.warning("ignored: no enabled instrument has the identifier %r", identifier)
            return
        for target in targets:
            target.relay(payload)
