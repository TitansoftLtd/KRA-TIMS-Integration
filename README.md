### KRA TIMS Integration

ERPNext integration with Kenya KRA **TIMS** for fiscal signing of Sales Invoices.

- **Device signing:** submitted invoices are sent to a TIMS device over HTTP, automatically on submit or with **Sign with KRA**. The CU invoice number, CU serial, verify URL and QR code come back onto the invoice.
- **Manual signing:** for invoices signed on a Type A device outside ERPNext, an Accounts Manager enters the CU details with **Enter KRA Details**.
- **Credit and debit notes** are signed against the original invoice's CU number.
- **KRA Device Logs** on each invoice record every signing attempt.
- **KRA VAT Report** lists output VAT per invoice and credit note with its CU numbers and signing status.
- **Sales Invoice (New)** print format with a CU and QR footer.

Requires ERPNext.

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch develop
bench --site <site> install-app tims_integration
bench --site <site> migrate
```

### Setup

Create a **TIMS Settings** record for each Company that signs with KRA:

- Tick **Enable Tax Integration** and choose the **Signing Method**: Device or Manual.
- For Device: set the **Base URL**, **Access Token** and **QR Code Endpoint**, and choose whether to **Sign Automatically on Submit**. Use **Test Connection** to check the device.
- **Signing Start Date**: invoices dated from this day need signing. It defaults to the day you enable integration.

The invoice PIN is the Company's **Tax ID**, and the sale currency is the Company's **default currency**. Opening invoices are never signed.

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/tims_integration
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

gpl-3.0
