from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("quickfs_dj", "0022_required_residual_earnings"),
    ]

    operations = [
        migrations.AddField(
            model_name="tradedcompanies",
            name=name,
            field=models.CharField(blank=True, max_length=30, null=True),
        )
        for name in ("primary_ticker", "isin", "venue")
    ]
