from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
HERE=Path(__file__).resolve().parent
names=[('01_обложка_актёр-первого-плана.jpg','01_cover_actor.jpg'),('02_235-hp_разгон-до-100.jpg','02_power_acceleration.jpg'),('03_активный-спойлер.jpg','03_active_spoiler.jpg'),('04_электронная-заслонка-выхлопа.jpg','04_electronic_exhaust.jpg'),('05_подсветка-256-цветов.jpg','05_ambient_lighting_256.jpg'),('06_подогрев-сидений-руля-стёкол.jpg','06_heated_seats_wheel_glass.jpg'),('07_сравнение-стоимости-ТО.jpg','07_maintenance_cost_comparison.jpg')]
with ZipFile(HERE/'Серия_Changan_UNI-V_7_карточек.zip','w',ZIP_DEFLATED) as z:
    for name,archive_name in names: z.write(HERE/name,arcname=archive_name)
