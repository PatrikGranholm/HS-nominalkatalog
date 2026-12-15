from pipeline.years import years


def test_years_ranges_centuries():
    assert years("Brev 1758 och 1760") == [[1758, 1758], [1760, 1760]]
    assert years("Handlingar 1661-63") == [[1661, 1663]]
    assert years("församlingar 1685-1730 m.m.") == [[1685, 1730]]
    assert years("Pjäshäfte Dramaten spelåret 1979/80.") == [[1979, 1980]]
    assert years("Handskrift från 1400-talet. Papper.") == [[1400, 1499]]
    assert years("från 1700 - talet") == [[1700, 1799]]


def test_early_and_joined_centuries():
    assert years("Handskrift från 700-talet.") == [[700, 799]]
    assert years("Fragment från 900-t. Perg. 2 bl. 4:o.") == [[900, 999]]
    assert years("Handskr. fr. 900-t. 1000-talet") == [[900, 1099]]
    assert years("Hs från 800- 1. 900-t. antagl.") == [[800, 999]]
    assert years("Handlingar från 1600- och 1700-talen.") == [[1600, 1799]]
    assert years("Handskrift från 1400- el.1500-talet.") == [[1400, 1599]]
    assert years("1500-och 1600-talen") == [[1500, 1699]]
    # three-digit numbers other than centuries are still not years
    assert years("Krönika för åren 760 till och med 911.") == []


def test_decades():
    assert years("på tyska från 1690-talet. Fol") == [[1690, 1699]]
    assert years("till början af 1790-talet") == [[1790, 1799]]
    assert years("på 1780- och 1790-talen") == [[1780, 1799]]
    assert years("från 1780- och 90-talen.") == [[1780, 1799]]
    assert years("Tyskland under 1920 och 30-talen.") == [[1920, 1939]]
    assert years("Samlingar i Upsala 1650 och 1660-talen.") == [[1650, 1669]]
    assert years("[1740-50-talet] På") == [[1740, 1759]]
    assert years("Geijer, 1740-60-talet.") == [[1740, 1769]]
    assert years("Holland på 1680-90 talen") == [[1680, 1699]]
    assert years("från 1860- och -70-talets Paris") == [[1860, 1879]]
    assert years("senare hälften af 1750- eller 1760-talet.") == [[1750, 1769]]
    assert years("1790- och 1800-talen") == [[1790, 1809]]
    # centuries, joined by a hyphen or with the first shortened
    assert years("episcopo. 1300-1400-talet. 9 f") == [[1300, 1499]]
    assert years("uppsatser från 1600-1700-t. X.33") == [[1600, 1799]]
    assert years("Handskrift från 1300-1.1400-talet.") == [[1300, 1499]]
    assert years("Hs från 1200 l. 1300-t. Perg") == [[1200, 1399]]
    assert years("Handskrift från 16- och 1700-talen].") == [[1600, 1799]]
    assert years("1400- & 1500-talen") == [[1400, 1599]]
    # no century given, or not a decade
    assert years("i Örebro på 80- och 90-talen.") == []
    assert years("gamla visan om 40-talet.") == []
    assert years("adel från år 1569 t.o.m. 1600") == [[1569, 1569], [1600, 1600]]
    # the two don't make one interval: the second alone, and the first as a year
    assert years("Upsaliae på 1650 och 1600-talen") == [[1600, 1699]]
    assert years("Brev 12, 1760-talet") == [[1760, 1769]]


def test_not_years():
    assert years("acc. 1972/16, 53") == []
    assert years("Brev.\n1949/31") == []
    assert years("8 bl. & 96 pag. s. 1234") == []
    assert years("Rålamb. Fol., nr 1500") == []
    assert years("1635 brev från 347 brevskrivare, 1677 brev") == []
    assert years("Brev 1635 från Uppsala") == [[1635, 1635]]
    assert years("Se: Armfelt, G. M.: Brev till A- från... * D. 1024.") == []
    assert years("Codex Gigas = A. 148. Vs. 1024") == []
    assert years("Dat. 1758. Brev d.4 Dec. 1630") == [[1630, 1630], [1758, 1758]]
    assert years("kvitto för 1200 kr; 1080 riksdaler; 1100-årsminnet") == []
    assert years("Se: Anckarström.\nD 1020 c") == []
    assert years("Om 1758 års riksdag") == [[1758, 1758]]
    assert years("1812 och 1818 års riksdagar.D.1059: 1-4.") == [[1812, 1812], [1818, 1818]]
    assert years("15 Mars 1808. 4:o.Orig. D. 1034, 1035.") == [[1808, 1808]]
    assert years("= s. 835-1071 i En blå bok, den fullständiga.") == []
    assert years("Dagbok 1718-1726, pp. 1002-1044") == [[1718, 1726]]
    assert years("&\nWuolijoki, Hella (1886-1954)\nPäshäfte Dramaten spelåret 1996/97") == [[1996, 1997]]
    assert years("Lindblom, Carl Axel (1856- ) Några minnen 1873-1913") == [[1873, 1913]]
    assert years("Handlingar (1661-63) rörande Uppsala") == [[1661, 1663]]


def test_life_years():
    from pipeline.years import life_years
    assert life_years("1866-1930") == [[1866, 1930]]
    assert life_years("1642-98") == [[1642, 1698]]
    assert life_years("omkr.1550-1624") == [[1550, 1624]]
    assert life_years("c:a1647-1697") == [[1647, 1697]]
    assert life_years("1751-omkr.1818") == [[1751, 1818]]
    assert life_years("f.1743,d.1820") == [[1743, 1820]]
    assert life_years("1408el.1409-1470") == [[1408, 1470]]
    assert life_years("1200-talet") == [[1200, 1299]]
    assert life_years("tidigare1600-talet") == [[1600, 1699]]
    assert life_years("1660-talet-1724") == [[1660, 1724]]
    # only a birth or a death year: LIFESPAN years after or before it
    assert life_years("1849-") == [[1849, 1949]]
    assert life_years("1915-....") == [[1915, 2015]]
    assert life_years("1915-förf.") == [[1915, 2015]]
    assert life_years("f.1855") == [[1855, 1955]]
    assert life_years("-1609") == [[1509, 1609]]
    assert life_years("d.1868") == [[1768, 1868]]
    assert life_years("+1706") == [[1606, 1706]]
    assert life_years("Tullinspektör,d.1856") == [[1756, 1856]]
    # not life dates, or not usable
    assert life_years("445-385f.Kr.") == []
    assert life_years("N:o108") == []
    assert life_years("1974") == []
    assert life_years("670-1733") == []
    assert life_years("1690-it.tonsättare1675") == []
    assert life_years(None) == []
    # capped at 2015, when the cards were scanned
    assert life_years("1937-") == [[1937, 2015]]
    assert life_years("1866-1930") == [[1866, 1930]]
    assert life_years("2016-") == []


def test_birth_death():
    from pipeline.years import birth_death
    assert birth_death("1740-1795") == (1740, 1795)
    assert birth_death("1642-98") == (1642, 1698)
    assert birth_death("f.1743,d.1820") == (1743, 1820)
    assert birth_death("Lagerlöf,Selma,1858-1940,förf.") == (1858, 1940)
    assert birth_death("1788-1870.Musiker") == (1788, 1870)
    # approximate, partial or garbled: no exact years
    for d in ["omkr.1550-1624", "c:a1647-1697", "1751-omkr.1818", "dpt1667-1732", "1660-talet-1724",
              "1408el.1409-1470", "1849-", "-1609", "d.1868", "1200-talet", "445-385f.Kr.", "-164?",
              "1949-1912", "670-1733", "1444-5-1510", "1678-1755/1771", None]:
        assert birth_death(d) is None, d
