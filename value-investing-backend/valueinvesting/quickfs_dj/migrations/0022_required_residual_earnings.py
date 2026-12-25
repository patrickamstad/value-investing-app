# required_*: calculated backwards from the price (what must be earned). Without prefix: actually achieved.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("quickfs_dj", "0021_remove_epv"),
    ]

    operations = [
        migrations.RenameField(
            model_name="screenerdata",
            old_name="residual_earnings_50_mos",
            new_name="required_residual_earnings_50_mos",
        ),
        migrations.RenameField(
            model_name="screenerdata",
            old_name="residual_earnings_30_mos",
            new_name="required_residual_earnings_30_mos",
        ),
        migrations.RenameField(
            model_name="valuation",
            old_name="residual_earnings_50_mos",
            new_name="required_residual_earnings_50_mos",
        ),
        migrations.RenameField(
            model_name="valuation",
            old_name="residual_earnings_30_mos",
            new_name="required_residual_earnings_30_mos",
        ),
        migrations.AlterField(
            model_name="screenerdata",
            name="required_residual_earnings_30_mos",
            field=models.FloatField(
                blank=True,
                null=True,
                verbose_name="Required Residual Earnings (30% MoS)",
            ),
        ),
        migrations.AlterField(
            model_name="screenerdata",
            name="required_residual_earnings_50_mos",
            field=models.FloatField(
                blank=True,
                null=True,
                verbose_name="Required Residual Earnings (50% MoS)",
            ),
        ),
        migrations.AlterField(
            model_name="screenerdata",
            name="residual_earnings_3y_avg",
            field=models.FloatField(
                blank=True, null=True, verbose_name="Actual Residual Earnings (3Y Avg)"
            ),
        ),
        migrations.AlterField(
            model_name="screenerdata",
            name="residual_earnings_ttm",
            field=models.FloatField(
                blank=True, null=True, verbose_name="Actual Residual Earnings (TTM)"
            ),
        ),
        migrations.AlterField(
            model_name="screenerdata",
            name="residual_earnings_ttm_equity",
            field=models.FloatField(
                blank=True,
                null=True,
                verbose_name="Actual Residual Earnings (TTM, equity method)",
            ),
        ),
        migrations.AlterField(
            model_name="screenerdata",
            name="residual_earnings_ttm_operating",
            field=models.FloatField(
                blank=True,
                null=True,
                verbose_name="Actual Residual Earnings (TTM, operating method)",
            ),
        ),
    ]
