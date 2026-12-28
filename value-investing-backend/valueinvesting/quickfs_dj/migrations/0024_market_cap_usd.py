from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("quickfs_dj", "0023_listing_info"),
    ]

    operations = [
        migrations.AddField(
            model_name="screenerdata",
            name="market_cap_usd",
            field=models.FloatField(blank=True, null=True, verbose_name="Market Cap (USD)"),
        ),
        migrations.AddField(
            model_name="screenerdata",
            name="net_operating_assets_q",
            field=models.FloatField(blank=True, null=True),
        ),
    ]
