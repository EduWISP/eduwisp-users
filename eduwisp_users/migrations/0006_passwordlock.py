import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("eduwisp_users", "0005_apptoken"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PasswordLock",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("failed_attempts", models.PositiveSmallIntegerField(default=0, verbose_name="tentativi sbagliati")),
                ("locked_at", models.DateTimeField(blank=True, null=True, verbose_name="bloccato il")),
                ("reset_token_hash", models.CharField(blank=True, default="", editable=False, max_length=64)),
                ("reset_expires_at", models.DateTimeField(blank=True, null=True, verbose_name="link valido fino al")),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="password_lock", to=settings.AUTH_USER_MODEL, verbose_name="utente")),
            ],
            options={"verbose_name": "blocco per password sbagliate", "verbose_name_plural": "blocchi per password sbagliate"},
        ),
    ]
