# Qavorel Live Gainers

The live gainers layer runs before the nightly digest and seeds mover/setup/emerging
selection with current market gainers. It uses provider-supported data paths such
as `yfinance` screeners, manual seed tickers, and local provider cache fallback.

It does not scrape Yahoo HTML, execute trades, place orders, or alter Qavorel
scoring. Gainers are discovery input only.
