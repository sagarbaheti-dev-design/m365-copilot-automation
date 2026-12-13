---
title: "Cedarbrook CPA Group: File Naming and Filing Guide"
subtitle: "Firm handbook, section 4 (fictional firm, demo content)"
---

# Folder structure

Clients library > "<Client ID> <Client name>" > <Tax year> > <Document type>

Example: Clients/CL-1003 James and Lena Okafor/2026/1099-B/

Each client folder also has a "_Needs review" subfolder for files the intake flow could not identify.

# File names

<Client ID>_<Document type>_<Tax year>_<Received date YYYYMMDD>.<extension>

Example: CL-1003_1099-B_2026_20270212.pdf

If two files would get the same name, the second gets "-2" before the extension.

# Document types the intake flow recognizes

W-2, 1099-INT, 1099-DIV, 1099-B, 1099-NEC, K-1, 1098, Payroll register, Childcare receipts, Bank statement, Prior-year return, Receipts, Vendor invoice. Anything else goes to "_Needs review".

# Library columns

ClientID, DocType, TaxYear and Engagement are set by the intake flow. Use the library views "Received this week" and "Needs review" to work the queue.
