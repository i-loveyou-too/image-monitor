from __future__ import annotations

from importlib import import_module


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
