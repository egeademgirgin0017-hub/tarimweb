"""PDF Rapor olusturma modulu.

Canli endpoint'ler ``app/reports/routes.py`` icinde tanimlidir
(``/api/reports/weekly``, ``/api/reports/monthly``, ``/api/reports/farm-summary``,
``/api/reports/crop-yield``).

Not: Eskiden buradaki ``generate_weekly_report`` / ``generate_monthly_report``
yardimcilari hicbir yerden cagrilmiyordu (routes.py kendi PDF ureticisini
kullaniyor); olu kod temizligi kapsaminda kaldirildi.
"""
