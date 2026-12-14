"""
SQL for the LIVE mode (PharmaDW). >>> ADAPT THE TABLE / COLUMN NAMES HERE <<<
Each query must keep the column ALIASES (label, sales, qty, ...): the site reads those.
"{cat}" is replaced by " AND p.Category = ?" when a category filter is active.
"""
MAX_DATE = """SELECT MAX(d.FullDate) AS mx FROM FactSales f JOIN DimDate d ON d.DateKey = f.DateKey"""

SALES_MONTHLY = """
SELECT FORMAT(d.FullDate,'MMM yy') AS label, SUM(f.SalesAmount) AS sales, SUM(f.Quantity) AS qty, SUM(f.Margin) AS margin
FROM FactSales f JOIN DimDate d ON d.DateKey=f.DateKey JOIN DimProduct p ON p.ProductKey=f.ProductKey
WHERE d.FullDate >= ?{cat}
GROUP BY YEAR(d.FullDate), MONTH(d.FullDate), FORMAT(d.FullDate,'MMM yy')
ORDER BY YEAR(d.FullDate), MONTH(d.FullDate)"""

TOP_PRODUCTS = """
SELECT TOP 7 p.ProductName AS name, SUM(f.SalesAmount) AS sales
FROM FactSales f JOIN DimDate d ON d.DateKey=f.DateKey JOIN DimProduct p ON p.ProductKey=f.ProductKey
WHERE d.FullDate >= ?{cat}
GROUP BY p.ProductName ORDER BY SUM(f.SalesAmount) DESC"""

BY_CATEGORY = """
SELECT p.Category AS category, SUM(f.SalesAmount) AS sales
FROM FactSales f JOIN DimDate d ON d.DateKey=f.DateKey JOIN DimProduct p ON p.ProductKey=f.ProductKey
WHERE d.FullDate >= ?
GROUP BY p.Category ORDER BY SUM(f.SalesAmount) DESC"""

# current stock snapshot, one row per product
STOCK = """
SELECT p.ProductName AS name, sp.SupplierName AS supplier, s.StockQty AS stock,
       s.ReorderLevel AS reorder, s.AvgDailySales AS daily, s.StockValue AS value
FROM FactStock s JOIN DimProduct p ON p.ProductKey=s.ProductKey JOIN DimSupplier sp ON sp.SupplierKey=p.SupplierKey"""

# output of your K-Means (RFM) notebook, saved as a table
SEGMENTS = """
SELECT CAST(m.CustomerKey AS varchar(20)) AS customer, m.Segment AS segment,
       m.Recency AS recency, m.Frequency AS frequency, m.Monetary AS monetary
FROM MLCustomerSegments m"""

# output of your DBSCAN notebook, saved as a table
ANOMALIES = """
SELECT a.CaseType AS type, a.CustomerName AS customer, p.ProductName AS product, a.Detail AS detail, a.Score AS score
FROM MLAnomalies a LEFT JOIN DimProduct p ON p.ProductKey = a.ProductKey"""
