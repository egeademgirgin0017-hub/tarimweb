"""Excel Export modulu.

Canli endpoint'ler ``app/excel_export/routes.py`` icinde tanimlidir
(``/api/excel/*``). Bu paket yalnizca blueprint'i barindirir.

Not: Eskiden burada bulunan ``export_*_to_excel`` yardimcilari hicbir
yerden cagrilmiyordu (routes.py kendi sayfa kurucularini kullaniyor);
olu kod temizligi kapsaminda kaldirildi.
"""
