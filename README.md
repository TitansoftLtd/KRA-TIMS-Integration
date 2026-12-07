### KRA TIMS Integration

ERPNext integration with Kenya KRA **TIMS** for fiscal signing of Sales Invoices.

- **Device signing:** submitted invoices are sent to a TIMS device over HTTP, automatically on submit or with **Sign with KRA**. The CU invoice number, CU serial, verify URL and QR code come back onto the invoice.
- **Manual signing:** for invoices signed on a Type A device outside ERPNext, an Accounts Manager enters the CU details with **Enter KRA Details**.
- **Credit and debit notes** are signed against the original invoice's CU number.
- **KRA Device Logs** on each invoice record every signing attempt.
- **KRA VAT Report** lists output VAT per invoice and credit note with its CU numbers and signing status.
- **Sales Invoice TIMS** print format: customer and supplier PINs, items with VAT, and a KRA TIMS box with the CU numbers, signing time and a QR code for KRA verification.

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

### Screenshots

The screenshots use demo data with placeholder PINs and CU numbers. The device screenshots were taken against a local stand-in for a TIMS device.

#### Device signing

**TIMS Settings** with the Device method: the device's Base URL and Access Token, and invoices signed automatically on submit.

![TIMS Settings, Device](docs/screenshots/tims-settings-device.png)

**Test Connection** checks the setup and whether the device answers, without signing anything. Each test is kept in the Test Log.

![TIMS Settings, Connection Test](docs/screenshots/tims-settings-connection-test.png)

**A failed attempt:** when the device can't sign, the invoice stays unsigned and **More Actions > Retry Invoice Signing** sends it again.

![Sales Invoice, Retry Invoice Signing](docs/screenshots/sales-invoice-device-retry.png)

**After the retry:** the TIMS tab holds the CU invoice and serial numbers and signing time from the device, the QR code link, and the signing log with both attempts, the failed one (HTTP 503) and the successful one (HTTP 200).

![Sales Invoice signed by the device](docs/screenshots/sales-invoice-device-signed.png)

#### Manual signing

**TIMS Settings** with the Manual method, for invoices signed on a Type A device outside ERPNext:

![TIMS Settings, Manual](docs/screenshots/tims-settings-manual.png)

**An invoice awaiting KRA details:** a banner prompts for them, and an Accounts Manager enters them from **More Actions > Enter KRA Details**.

![Sales Invoice awaiting KRA details](docs/screenshots/sales-invoice-manual-awaiting.png)

**After the details are entered:** the TIMS tab shows the CU numbers, the KRA verify URL, the QR code link, and a log row recording who entered them.

![Sales Invoice with KRA details entered](docs/screenshots/sales-invoice-manual-signed.png)

#### Reports and printing

**KRA VAT Report:** output VAT per invoice and credit note, with CU numbers and signing status.

![KRA VAT Report](docs/screenshots/kra-vat-report.png)

**Sales Invoice TIMS print format:** the customer and supplier with their KRA PINs, the items with VAT, and, once the invoice is signed, a KRA TIMS box with the CU numbers, signing time, customer PIN and a QR code that opens the KRA verification page. It uses the Company's default letter head.

![Sales Invoice print format](docs/screenshots/print-format.png)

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
