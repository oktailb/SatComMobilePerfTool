"""
Geographical Server Presets Registry for Helicopter SatCom Benchmark.
Provides categorized public and local iperf3 benchmark endpoints across regions:
- Japan & Asia-Pacific (including user's historical 89.187.160.1 Tokyo target)
- France & Europe (Scaleway Paris, Bouygues Telecom, Clouvider, Tele2)
- North America (Hurricane Electric, Clouvider East/West/Central)
- Local Loopback (127.0.0.1 embedded standalone)
- Custom / Manual input
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class ServerPreset:
    id: str
    region_key: str
    label_en: str
    label_fr: str
    label_ja: str
    address: str
    port: int = 5201
    note: str = ""

    def formatted_target(self) -> str:
        """Returns host or host:port if port is non-standard."""
        if not self.address:
            return ""
        if self.port and self.port != 5201:
            return f"{self.address}:{self.port}"
        return self.address

    def get_localized_label(self, lang: str = "en") -> str:
        if lang == "fr":
            return self.label_fr
        elif lang == "ja":
            return self.label_ja
        return self.label_en


REGIONS_ORDER = [
    ("all", "region_all"),
    ("jp_asia", "region_jp_asia"),
    ("europe", "region_europe"),
    ("north_america", "region_north_america"),
    ("local", "region_local"),
    ("custom", "region_custom"),
]


SERVER_PRESETS: list[ServerPreset] = [
    # -------------------------------------------------------------
    # 🇯🇵 Japan & Asia-Pacific
    # -------------------------------------------------------------
    ServerPreset(
        id="jp_tokyo_hist",
        region_key="jp_asia",
        label_en="Tokyo, Japan (89.187.160.1 - Historical Target)",
        label_fr="Tokyo, Japon (89.187.160.1 - Cible Historique)",
        label_ja="東京・日本 (89.187.160.1 - 初期サーバー)",
        address="89.187.160.1",
        port=5201,
        note="User original test server in Tokyo"
    ),
    ServerPreset(
        id="jp_tokyo_komagome",
        region_key="jp_asia",
        label_en="Tokyo / Komagome (HostHatch Port 30001)",
        label_fr="Tokyo / Komagome (HostHatch Port 30001)",
        label_ja="東京・駒込 (HostHatch Port 30001)",
        address="23.249.60.154",
        port=30001,
        note="Public active Japanese node"
    ),
    ServerPreset(
        id="jp_tokyo_dc",
        region_key="jp_asia",
        label_en="Tokyo Datacenter (Port 30001)",
        label_fr="Tokyo Datacenter (Port 30001)",
        label_ja="東京データセンター (Port 30001)",
        address="66.35.31.81",
        port=30001,
        note="Active Tokyo node"
    ),
    ServerPreset(
        id="hk_hosthatch",
        region_key="jp_asia",
        label_en="Hong Kong (HostHatch Port 30003)",
        label_fr="Hong Kong (HostHatch Port 30003)",
        label_ja="香港 (HostHatch Port 30003)",
        address="23.249.58.14",
        port=30003,
        note="Asia HostHatch"
    ),
    ServerPreset(
        id="hk_datacenter",
        region_key="jp_asia",
        label_en="Hong Kong Datacenter (Port 5201)",
        label_fr="Hong Kong Datacenter (Port 5201)",
        label_ja="香港データセンター (Port 5201)",
        address="84.17.57.129",
        port=5201,
        note="Asia Datacenter"
    ),

    # -------------------------------------------------------------
    # 🇪🇺 France & Europe
    # -------------------------------------------------------------
    ServerPreset(
        id="fr_paris_online",
        region_key="europe",
        label_en="Paris, France (Online.net / Scaleway)",
        label_fr="Paris, France (Online.net / Scaleway)",
        label_ja="パリ・フランス (Online.net / Scaleway)",
        address="ping.online.net",
        port=5201,
        note="Standard French Gigabit iperf3 reference"
    ),
    ServerPreset(
        id="fr_paris_bouygues",
        region_key="europe",
        label_en="Paris, France (Bouygues Telecom)",
        label_fr="Paris, France (Bouygues Telecom)",
        label_ja="パリ・フランス (Bouygues Telecom)",
        address="bouygues.testdebit.info",
        port=5201,
        note="Public French Speedtest node"
    ),
    ServerPreset(
        id="nl_ams_clouvider",
        region_key="europe",
        label_en="Amsterdam, Netherlands (Clouvider 10G)",
        label_fr="Amsterdam, Pays-Bas (Clouvider 10G)",
        label_ja="アムステルダム・オランダ (Clouvider 10G)",
        address="ams.speedtest.clouvider.net",
        port=5201,
        note="Western Europe 10Gbps node"
    ),
    ServerPreset(
        id="de_fra_clouvider",
        region_key="europe",
        label_en="Frankfurt, Germany (Clouvider 10G)",
        label_fr="Francfort, Allemagne (Clouvider 10G)",
        label_ja="フランクフルト・ドイツ (Clouvider 10G)",
        address="fra.speedtest.clouvider.net",
        port=5201,
        note="Central Europe DE-CIX"
    ),
    ServerPreset(
        id="uk_lon_clouvider",
        region_key="europe",
        label_en="London, UK (Clouvider 10G)",
        label_fr="Londres, Royaume-Uni (Clouvider 10G)",
        label_ja="ロンドン・英国 (Clouvider 10G)",
        address="lon.speedtest.clouvider.net",
        port=5201,
        note="UK LINX node"
    ),
    ServerPreset(
        id="se_tele2",
        region_key="europe",
        label_en="Stockholm, Sweden (Tele2)",
        label_fr="Stockholm, Suède (Tele2)",
        label_ja="ストックホルム・スウェーデン (Tele2)",
        address="speedtest.tele2.net",
        port=5201,
        note="Nordic Europe node"
    ),

    # -------------------------------------------------------------
    # 🇺🇸 North America
    # -------------------------------------------------------------
    ServerPreset(
        id="us_ca_he",
        region_key="north_america",
        label_en="California, USA (Hurricane Electric)",
        label_fr="Californie, USA (Hurricane Electric)",
        label_ja="カリフォルニア・米国 (Hurricane Electric)",
        address="iperf.he.net",
        port=5201,
        note="Fremont backbone node"
    ),
    ServerPreset(
        id="us_nyc_clouvider",
        region_key="north_america",
        label_en="New York, USA (Clouvider 10G)",
        label_fr="New York, USA (Clouvider 10G)",
        label_ja="ニューヨーク・米国 (Clouvider 10G)",
        address="nyc.speedtest.clouvider.net",
        port=5201,
        note="US East Coast"
    ),
    ServerPreset(
        id="us_la_clouvider",
        region_key="north_america",
        label_en="Los Angeles, USA (Clouvider 10G)",
        label_fr="Los Angeles, USA (Clouvider 10G)",
        label_ja="ロサンゼルス・米国 (Clouvider 10G)",
        address="la.speedtest.clouvider.net",
        port=5201,
        note="US West Coast"
    ),
    ServerPreset(
        id="us_chi_clouvider",
        region_key="north_america",
        label_en="Chicago, USA (Clouvider 10G)",
        label_fr="Chicago, USA (Clouvider 10G)",
        label_ja="シカゴ・米国 (Clouvider 10G)",
        address="chi.speedtest.clouvider.net",
        port=5201,
        note="US Midwest node"
    ),
    ServerPreset(
        id="us_dal_clouvider",
        region_key="north_america",
        label_en="Dallas, USA (Clouvider 10G)",
        label_fr="Dallas, USA (Clouvider 10G)",
        label_ja="ダラス・米国 (Clouvider 10G)",
        address="dal.speedtest.clouvider.net",
        port=5201,
        note="US South node"
    ),

    # -------------------------------------------------------------
    # 🖥️ Local Embedded Loopback
    # -------------------------------------------------------------
    ServerPreset(
        id="local_loopback",
        region_key="local",
        label_en="Embedded Local Server (127.0.0.1)",
        label_fr="Serveur Embarqué Local (127.0.0.1)",
        label_ja="内蔵ローカルサーバー (127.0.0.1)",
        address="127.0.0.1",
        port=5201,
        note="Offline standalone desktop test"
    ),

    # -------------------------------------------------------------
    # ✏️ Custom Manual
    # -------------------------------------------------------------
    ServerPreset(
        id="custom_manual",
        region_key="custom",
        label_en="Custom Server (Manual IP / Host)...",
        label_fr="Serveur Personnalisé (Saisie manuelle)...",
        label_ja="カスタムサーバー (手動入力)...",
        address="",
        port=5201,
        note="Custom gateway, SatCom terminal or private SDR"
    ),
]


def get_presets_for_region(region_key: Optional[str] = None) -> list[ServerPreset]:
    """Returns presets matching the given region_key ('all' returns all except custom)."""
    if not region_key or region_key == "all":
        return [p for p in SERVER_PRESETS if p.region_key != "custom"] + [
            p for p in SERVER_PRESETS if p.region_key == "custom"
        ]
    return [p for p in SERVER_PRESETS if p.region_key == region_key]


def find_preset_by_address(address: str) -> Optional[ServerPreset]:
    """Finds preset matching the given address/port string."""
    addr = address.strip()
    for p in SERVER_PRESETS:
        if p.formatted_target() == addr or p.address == addr:
            return p
    return None
