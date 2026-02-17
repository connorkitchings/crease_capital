#!/usr/bin/env python3
"""
Email alert wrapper for data quality checks.

Usage:
    python scripts/quality_alert.py
    python scripts/quality_alert.py --email your@email.com
    python scripts/quality_alert.py --thresholds
"""

import argparse
import json
import smtplib
import sys
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.ingestion.quality_checks import run_quality_checks


def send_email_alert(
    report_file: str,
    to_email: str,
    from_email: str = "crease-capital-alerts@creasecapital.local",
    smtp_server: str = "localhost",
    smtp_port: int = 25,
) -> None:
    """
    Send email alert with quality check results.

    Args:
        report_file: Path to JSON quality report
        to_email: Recipient email address
        from_email: Sender email address
        smtp_server: SMTP server hostname
        smtp_port: SMTP server port
    """
    # Load report
    with open(report_file, "r") as f:
        report = json.load(f)

    # Determine status
    summary = report.get("summary", {})
    failed = summary.get("fail", 0)
    warnings = summary.get("warning", 0)
    passed = summary.get("pass", 0)

    # Create subject and priority
    if failed > 0:
        subject = "❌ FAILED: Data Quality Check Report"
        priority = "High"
    elif warnings > 0:
        subject = "⚠️  WARNING: Data Quality Check Report"
        priority = "Medium"
    else:
        subject = "✅ PASSED: Data Quality Check Report"
        priority = "Low"

    timestamp = report.get("run_at", "Unknown")
    subject = f"{subject} - {timestamp}"

    # Build email body
    body_parts = [
        "Data Quality Check Report",
        f"Run at: {timestamp}",
        f"Status: {priority}",
        "",
        "Summary:",
        f"  Total: {summary.get('total', 0)}",
        f"  Passed: {passed}",
        f"  Warnings: {warnings}",
        f"  Failed: {failed}",
        "",
        "Checks:",
    ]

    for check in report.get("checks", []):
        status = check.get("status", "unknown")
        check_name = check.get("check_name", "Unknown")
        message = check.get("message", "No message")

        # Add emoji for status
        if status == "pass":
            status_icon = "✅"
        elif status == "warning":
            status_icon = "⚠️"
        else:
            status_icon = "❌"

        body_parts.append(f"  {status_icon} [{status.upper()}] {check_name}")
        body_parts.append(f"       {message}")

        # Add details if failed or warning
        if status in ["fail", "warning"]:
            details = check.get("details", {})
            if details:
                body_parts.append("       Details:")
                for key, value in details.items():
                    if isinstance(value, list):
                        value_str = ", ".join(str(v) for v in value[:5])
                        if len(details.get(key, [])) > 5:
                            value_str += f" ... and {len(value) - 5} more"
                    else:
                        value_str = str(value)
                    body_parts.append(f"         - {key}: {value_str}")

        body_parts.append("")

    body_parts.extend(
        [
            "",
            "Full report attached as JSON.",
            "",
            "---",
            "Crease Capital Quality Monitor",
        ]
    )

    body = "\n".join(body_parts)

    # Create email
    msg = MIMEMultipart()
    msg["From"] = from_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["Date"] = datetime.now().strftime("%a, %d %b %Y %H:%M:%S %z")

    # Attach text body
    text_part = MIMEText(body, "plain")
    msg.attach(text_part)

    # Attach JSON report
    with open(report_file, "r") as f:
        attachment = MIMEText(f.read(), "plain")
        attachment.add_header(
            "Content-Disposition", "attachment", filename=Path(report_file).name
        )
        msg.attach(attachment)

    # Send email
    try:
        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.send_message(msg)
        print(f"Email sent to {to_email}")
    except Exception as e:
        print(f"Failed to send email: {e}", file=sys.stderr)
        sys.exit(1)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run quality checks and send email alerts on failures/warnings"
    )
    parser.add_argument(
        "--email",
        type=str,
        help="Email address to send alerts to",
    )
    parser.add_argument(
        "--from",
        type=str,
        dest="from_email",
        default="crease-capital-alerts@creasecapital.local",
        help="Sender email address",
    )
    parser.add_argument(
        "--smtp-server",
        type=str,
        default="localhost",
        help="SMTP server hostname",
    )
    parser.add_argument(
        "--smtp-port",
        type=int,
        default=25,
        help="SMTP server port",
    )
    parser.add_argument(
        "--report",
        type=str,
        help="Path to save quality report JSON",
    )
    parser.add_argument(
        "--max-age",
        type=int,
        default=60,
        help="Maximum data age in minutes",
    )
    parser.add_argument(
        "--min-coverage",
        type=float,
        default=80.0,
        help="Minimum coverage percentage",
    )
    parser.add_argument(
        "--anomaly-threshold",
        type=int,
        default=50,
        help="Line movement anomaly threshold",
    )
    args = parser.parse_args()

    # Generate report filename
    if not args.report:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        args.report = f"artifacts/quality_reports/quality_report_{timestamp}.json"

    # Ensure directory exists
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)

    # Run quality checks
    print("Running quality checks...")
    report = run_quality_checks(
        max_age_minutes=args.max_age,
        min_coverage_pct=args.min_coverage,
        anomaly_threshold=args.anomaly_threshold,
    )

    # Save report
    with open(args.report, "w") as f:
        json.dump(report.to_dict(), f, indent=2)
    print(f"Report saved to: {args.report}")

    # Print summary
    summary = report.summary
    print("\nSummary:")
    print(f"  Total: {summary['total']}")
    print(f"  Passed: {summary['pass']}")
    print(f"  Warnings: {summary['warning']}")
    print(f"  Failed: {summary['fail']}")

    # Send email if provided and has failures/warnings
    if args.email and (report.has_failures or report.has_warnings):
        print(f"\nSending email to {args.email}...")
        send_email_alert(
            report_file=args.report,
            to_email=args.email,
            from_email=args.from_email,
            smtp_server=args.smtp_server,
            smtp_port=args.smtp_port,
        )
        return 1 if report.has_failures else 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
