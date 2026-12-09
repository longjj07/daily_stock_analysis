# -*- coding: utf-8 -*-
"""Unit tests for the US data-source fallbacks (Sina quote/index, Akshare daily)."""
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from data_provider.yfinance_fetcher import YfinanceFetcher
from data_provider.realtime_types import RealtimeSource


SINA_NVDA = (
    'var hq_str_gb_nvda="英伟达,138.8100,-7.81,2026-12-07 10:49:09,-11.7600,'
    '140.0500,141.1800,136.5100,243.1200,124.2500,345830898,367659043,'
    '3345321000000,9.34,14.860000,0.00,2.37,0.00,0.00,24100000000,69,'
    '137.2000,-1.16,-1.61,Dec 06 09:49PM EST,Dec 04 04:00PM EST,150.5700,0,1,2026";'
)


class TestSinaUsQuoteFallback(unittest.TestCase):
    def setUp(self):
        self.fetcher = YfinanceFetcher()

    @patch('data_provider.yfinance_fetcher.urlopen')
    def test_sina_us_stock_quote_parses_fields(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = SINA_NVDA.encode('gbk')
        response.__enter__.return_value = response
        mock_urlopen.return_value = response

        quote = self.fetcher._get_us_stock_quote_from_sina('NVDA')

        self.assertIsNotNone(quote)
        self.assertEqual(quote.code, 'NVDA')
        self.assertEqual(quote.name, '英伟达')
        self.assertEqual(quote.source, RealtimeSource.SINA)
        self.assertEqual(quote.market, 'us')
        self.assertAlmostEqual(quote.price, 138.81, places=2)
        self.assertAlmostEqual(quote.change_pct, -7.81, places=2)
        self.assertAlmostEqual(quote.change_amount, -11.76, places=2)
        self.assertAlmostEqual(quote.open_price, 140.05, places=2)
        self.assertAlmostEqual(quote.high, 141.18, places=2)
        self.assertAlmostEqual(quote.low, 136.51, places=2)
        self.assertAlmostEqual(quote.pre_close, 150.57, places=2)
        self.assertEqual(quote.volume, 345830898)
        self.assertAlmostEqual(quote.amplitude, 3.10, places=2)

    @patch('data_provider.yfinance_fetcher.urlopen')
    def test_sina_empty_payload_returns_none(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = b'var hq_str_gb_nvda="";'
        response.__enter__.return_value = response
        mock_urlopen.return_value = response

        self.assertIsNone(self.fetcher._get_us_stock_quote_from_sina('NVDA'))

    @patch('data_provider.yfinance_fetcher.urlopen')
    def test_sina_us_index_quote_parses_fields(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = 'var hq_str_int_nasdaq="纳斯达克,22484.07,99.37,0.44";'.encode('gbk')
        response.__enter__.return_value = response
        mock_urlopen.return_value = response

        item = self.fetcher._get_us_index_quote_from_sina('IXIC')

        self.assertIsNotNone(item)
        self.assertEqual(item['code'], 'IXIC')
        self.assertAlmostEqual(item['current'], 22484.07, places=2)
        self.assertAlmostEqual(item['change'], 99.37, places=2)
        self.assertAlmostEqual(item['change_pct'], 0.44, places=2)
        self.assertAlmostEqual(item['prev_close'], 22384.70, places=2)

    @patch('data_provider.yfinance_fetcher.urlopen')
    def test_us_main_indices_uses_sina_when_yahoo_empty(self, mock_urlopen):
        sina_payloads = {
            'int_sp500': 'var hq_str_int_sp500="标普指数,6643.70,38.98,0.59";',
            'int_nasdaq': 'var hq_str_int_nasdaq="纳斯达克,22484.07,99.37,0.44";',
            'int_dji': 'var hq_str_int_dji="道琼斯,46247.29,299.97,0.65";',
        }

        def _fake_urlopen(request, timeout=0):
            url = request.full_url
            for symbol, payload in sina_payloads.items():
                if url.endswith(symbol):
                    response = MagicMock()
                    response.read.return_value = payload.encode('gbk')
                    response.__enter__.return_value = response
                    return response
            raise AssertionError(f'unexpected url {url}')

        mock_urlopen.side_effect = _fake_urlopen

        mock_ticker = MagicMock()
        mock_ticker.history.return_value = pd.DataFrame()
        mock_yf = MagicMock()
        mock_yf.Ticker.return_value = mock_ticker

        items = self.fetcher._get_us_main_indices(mock_yf)
        codes = {item['code'] for item in items}

        self.assertTrue({'SPX', 'IXIC', 'DJI'}.issubset(codes))
        spx = next(item for item in items if item['code'] == 'SPX')
        self.assertAlmostEqual(spx['current'], 6643.70, places=2)


class TestAkshareUsDailyFallback(unittest.TestCase):
    def test_fetch_raw_data_routes_us_to_sina_daily(self):
        from data_provider.akshare_fetcher import AkshareFetcher

        fetcher = AkshareFetcher()
        expected = pd.DataFrame({'日期': ['2026-12-04'], '收盘': [138.81]})
        with patch.object(fetcher, '_fetch_us_data', return_value=expected) as mocked:
            df = fetcher._fetch_raw_data('NVDA', '2026-10-05', '2026-12-05')
        mocked.assert_called_once_with('NVDA', '2026-10-05', '2026-12-05')
        self.assertIs(df, expected)

    def test_fetch_us_data_filters_range_and_renames(self):
        from data_provider.akshare_fetcher import AkshareFetcher

        fetcher = AkshareFetcher()
        raw = pd.DataFrame({
            'date': ['2026-10-02', '2026-10-05', '2026-12-04'],
            'open': [140.0, 141.0, 140.05],
            'high': [142.0, 143.0, 141.18],
            'low': [139.0, 140.0, 136.51],
            'close': [141.0, 142.0, 138.81],
            'volume': [1000, 2000, 345830898],
        })
        with patch('akshare.stock_us_daily', return_value=raw), \
                patch.object(fetcher, '_enforce_rate_limit', return_value=None), \
                patch.object(fetcher, '_set_random_user_agent', return_value=None):
            df = fetcher._fetch_us_data('NVDA', '2026-10-05', '2026-12-05')

        self.assertEqual(list(df['日期'].dt.strftime('%Y-%m-%d')), ['2026-10-05', '2026-12-04'])
        self.assertEqual(set(['日期', '开盘', '最高', '最低', '收盘', '成交量']).issubset(df.columns), True)
        self.assertAlmostEqual(float(df['收盘'].iloc[-1]), 138.81, places=2)


if __name__ == '__main__':
    unittest.main()