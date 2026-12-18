"""Secure relay layer.

A long-lived WebSocket relay is provided by ``server.realtime`` (Hub + /ws/device + /ws/control)
so the web panel never depends on serverless functions for persistent connections.
This package re-exports the hub for hosting the relay as a stand-alone process.
"""
from ..realtime.hub import Hub

__all__ = ["Hub"]
