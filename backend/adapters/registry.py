from __future__ import annotations

from importlib import import_module
from urllib.parse import urlparse


ADAPTER_SPECS = [
    ("adapters.smartstore", "SmartstoreAdapter"),
    ("adapters.smartstore", "NaverShoppingAdapter"),
    ("adapters.elevenst", "ElevenStAdapter"),
    ("adapters.gsshop", "GsShopAdapter"),
    ("adapters.cjonstyle", "CjOnstyleAdapter"),
    ("adapters.auction", "AuctionAdapter"),
    ("adapters.gmarket", "GmarketAdapter"),
    ("adapters.ssg", "SsgAdapter"),
    ("adapters.hnsmall", "HnsmallAdapter"),
    ("adapters.croket", "CroketAdapter"),
    ("adapters.cokington", "CokingtonAdapter"),
    ("adapters.shoppingntmall", "ShoppingntmallAdapter"),
    ("adapters.lfmall", "LfmallAdapter"),
    ("adapters.generic", "GenericAdapter"),
]


def get_adapter_for_url(url: str):
    import_errors: list[str] = []
    for module_name, class_name in ADAPTER_SPECS:
        try:
            module = import_module(module_name)
            adapter_cls = getattr(module, class_name)
            adapter = adapter_cls()
        except Exception as exc:
            import_errors.append(f"{module_name}.{class_name}: {type(exc).__name__}: {exc}")
            continue
        if adapter.match_url(url):
            return adapter
    detail = "; ".join(import_errors[-3:])
    raise ValueError(f"No adapter found for url: {url}" + (f" ({detail})" if detail else ""))


def identify_adapter_for_url(url: str) -> dict | None:
    """Return import-safe adapter metadata without falling through to GenericAdapter.

    The import preview needs to decide whether a URL is a supported marketplace
    without starting a crawl. GenericAdapter intentionally matches everything
    for manual crawl fallback, so it is not treated as a supported import target.
    """
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host == "brand.naver.com" or host.endswith(".brand.naver.com"):
        return {"platform": "smartstore", "adapter": "SmartstoreAdapter"}

    import_errors: list[str] = []
    for module_name, class_name in ADAPTER_SPECS:
        if class_name == "GenericAdapter":
            continue
        try:
            module = import_module(module_name)
            adapter_cls = getattr(module, class_name)
            adapter = adapter_cls()
        except Exception as exc:
            import_errors.append(f"{module_name}.{class_name}: {type(exc).__name__}: {exc}")
            continue
        if adapter.match_url(url):
            return {"platform": _platform_id_for_adapter(class_name), "adapter": class_name}
    return None


def _platform_id_for_adapter(class_name: str) -> str:
    return {
        "SmartstoreAdapter": "smartstore",
        "NaverShoppingAdapter": "naver_shopping",
        "ElevenStAdapter": "11st",
        "GsShopAdapter": "gsshop",
        "CjOnstyleAdapter": "cjonstyle",
        "AuctionAdapter": "auction",
        "GmarketAdapter": "gmarket",
        "SsgAdapter": "ssg",
        "HnsmallAdapter": "hnsmall",
        "CroketAdapter": "croket",
        "CokingtonAdapter": "cokington",
        "ShoppingntmallAdapter": "shoppingntmall",
        "LfmallAdapter": "lfmall",
    }.get(class_name, class_name.replace("Adapter", "").lower())
