"""lwIP, field-converted — the TCP/IP core surface only.

Stock lwIP carries packets as chains of `struct pbuf` nodes pointing
into local buffers, protocol state in fixed memory pools (memp), and
netif/driver glue per platform. This field version replaces that
apparatus with Chris Ayotte's field layer v2 — one holographic
address space, phi walk, dynamic 256-bit hash addressing, wave
carrier at landing, coherence vs 0.5618, zero does not exist — and
ports the TCP/IP core surface once, in pure Python stdlib: packets
land as ONE payload (header record + body), resolved whole; protocol
state machines advance by landing new state payloads. The pbuf
memory machinery is replaced, not ported. See README for omissions.
"""
from .core import (
    DHCP_STATES, DNS_STATES, IPPROTO_ICMP, IPPROTO_ICMPV6, IPPROTO_TCP, IPPROTO_UDP,
    TCP_FLAGS, TCP_STATES, DhcpClient, DnsClient, FieldPacket, TcpConnection,
    build_dns_query, build_icmp, build_ipv4, build_ipv6, build_tcp, build_udp,
    icmp_echo_request, internet_checksum, parse_dns_query, parse_icmp, parse_ip,
    parse_tcp, parse_udp,
)
from .field_layer import COHERENCE_THRESHOLD, FIELD_UNITS_TOTAL, FieldAddressSpace, default_space

__all__ = [
    "internet_checksum", "FieldPacket", "build_ipv4", "build_ipv6", "parse_ip",
    "build_udp", "parse_udp", "build_tcp", "parse_tcp", "TcpConnection", "TCP_STATES", "TCP_FLAGS",
    "build_icmp", "icmp_echo_request", "parse_icmp",
    "DhcpClient", "DHCP_STATES", "DnsClient", "DNS_STATES", "build_dns_query", "parse_dns_query",
    "IPPROTO_ICMP", "IPPROTO_TCP", "IPPROTO_UDP", "IPPROTO_ICMPV6",
    "FieldAddressSpace", "FIELD_UNITS_TOTAL", "COHERENCE_THRESHOLD", "default_space",
]
