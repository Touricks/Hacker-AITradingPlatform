# MarketDataProvider

`MarketDataProvider` is the app-facing data layer for market background. It is
modeled after `reference/UZI-Skill`:

- keep source metadata in a pure registry;
- route each capability through a primary-to-fallback chain;
- return an explicit result envelope so the app can distinguish data gaps from
  weak trading evidence;
- avoid vendor-only data calls because the current credential failed and the
  service may require a paid or vendor account.

## Public Interface

```python
from src.MarketDataProvider import MarketDataProvider

provider = MarketDataProvider()
provider.search_reports("AI 算力", brokers=["国泰海通"], report_type="industry")
provider.get_quote("300059", market="A")
provider.get_kline("300059", market="A")
provider.get_announcements("300059", market="A")
provider.get_news("东方财富 最新公告", market="A")
provider.get_company_profile("300059", market="A")
```

Concrete fetchers should be registered by source id:

```python
provider.register_fetcher("eastmoney_report", fetch_eastmoney_reports)
provider.register_fetcher("tencent_qt", fetch_tencent_quote)
```

## Initial Fallback Strategy

| Capability | Primary | Fallback |
|---|---|---|
| Research reports | Eastmoney report API | Hexun / Stockstar later |
| Announcements | CNInfo | AkShare / Eastmoney announcements |
| Quote | Eastmoney push2 | Tencent qt / Sina quote |
| K-line | AkShare | BaoStock / Tencent / Yahoo chart later |
| News/events | AkShare / public news HTTP | DuckDuckGo/search later |

Use data only as training context. The product should still output behavior
checks and risk-control feedback, not buy/sell recommendations.
