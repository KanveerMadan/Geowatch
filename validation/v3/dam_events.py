"""
FLOOD_V3_PLAN.md §5 / §6 step 1: the M7 Dam breach candidates, with what was found for each (footprint source,
licence, volume source) and whether it qualifies. An event qualifies only with BOTH a published flood/mudflow footprint
(EMS, UNOSAT, Sentinel Asia, a government source or a peer-reviewed paper, with a public URL and a usable licence)
AND a published released volume. Searched 2026-12-04, before flood-v3-lock; no footprint was vectorised or scored.

    python -m validation.v3.dam_events          # writes data/validation/manifests_v3/embankment_dam_breach.json
"""
from __future__ import annotations

import json
import os

from validation.v3 import protocol as P

# CHOICE (consistent with v1, validation/footprints.py): a licence is usable only when it is stated (v1 used CC BY 4.0
# and CC BY-SA). A map with no stated licence does not qualify. Failed fetches were retried and are listed; a failed
# fetch is never read as "no map".
CANDIDATES = [
    {"id": "swar_chaung_2018", "name": "Swar Chaung (Myanmar)", "dam": "water", "date": "2018-08-29",
     "footprint": None,
     "footprint_found": [
         {"source": "Sentinel Asia emergency observation, 29 Aug 2018 (ADPC, AIT, JAXA products of 4 and 11 Sep 2018)",
          "url": "https://sentinel-asia.org/EO/2018/article20180829MM.html", "licence": "none stated",
          "why_not": "the products map water in Bago-region townships on the Sittaung (Oktwin, Phyu, Kyauktaga, "
                     "Nyaunglaybin, Madauk, Waw, Pegu, Daik-U, Shwegyin) 6-13 days later, the wider monsoon flood; "
                     "none covers the Swa Chaung dam-break path (Yedashe)"}],
     "fetch_failures": ["reliefweb.int ADPC/MIMU map page: HTTP 403 (twice)",
                        "internationalfloodnetwork.org disastermap1802_en.pdf: TLS certificate mismatch"],
     "volume": None, "volume_found": "no published released or reservoir volume found (Sentinel Asia: '80% of water "
                                     "from the dam breach out')",
     "reason": "no published footprint of the dam-break flood with a usable licence; no published volume found"},
    {"id": "patel_solai_2018", "name": "Patel / Solai (Kenya)", "dam": "water", "date": "2018-05-09",
     "footprint": None,
     "footprint_found": [
         {"source": "Netherlands Red Cross 510, 'Kenya Dam Break' (floodzone.zip, 'Floodzone derived from satellite "
                    "imagery')", "url": "https://data.humdata.org/dataset/kenya-dam-break", "licence": "CC BY",
          "why_not": "the producer is an NGO data team, not one of the plan's footprint sources (EMS, UNOSAT, Sentinel "
                     "Asia, a government source or a peer-reviewed paper); §7 allows no other label source"},
         {"source": "USGS EROS image of the week, 29 May 2018", "url":
          "https://eros.usgs.gov/media-gallery/image-of-the-week/solai-dam-tragedy-kenya", "licence": "none stated",
          "why_not": "Landsat images only, no mapped extent"}],
     "volume": {"released_m3": 190000.0, "height_m": 30.0,
                "source": "Senate of Kenya select committee 2018, as cited by FLO-2D case study (and KHRC: 190 million "
                          "litres)", "url": "https://documentation.flo-2d.com/Build25/flo-2d_case_studies/breach/"
                                           "patel-milmet-failure/index.html"},
     "reason": "the only published footprint is from an NGO (Netherlands Red Cross 510), not a source the plan allows"},
    {"id": "situ_gintung_2009", "name": "Situ Gintung (Indonesia)", "dam": "water", "date": "2009-03-27",
     "footprint": None,
     "footprint_found": [
         {"source": "Sentinel Asia activation 'Flood in Indonesia on 27 March, 2009' (requester LAPAN)",
          "url": "https://sentinel-asia.org/EO/2009/article20090327ID.html", "licence": "none stated",
          "why_not": "an activation record with no map product"}],
     "fetch_failures": ["english.fitb.itb.ac.id (ITB note): DNS failure"],
     "volume": None, "volume_found": "estimates of 1.5-1.6 million m3 in a blog and an encyclopedia entry; no "
                                     "peer-reviewed or official figure read",
     "reason": "no published observed footprint found (the studies found map modelled inundation)"},
    {"id": "fundao_2015", "name": "Fundão / Mariana (Brazil)", "dam": "tailings", "date": "2015-11-05",
     "footprint": None,
     "footprint_found": [
         {"source": "Minas Gerais Força-Tarefa report (Decreto 46.892/2015), Feb 2016, Fig. 5 'Área afetada pelos "
                    "rejeitos na data de 12 de novembro de 2015' (IEF, Landsat 8)",
          "url": "https://www.agenciaminas.mg.gov.br/ckeditor_assets/attachments/770/relatorio_final_ft_03_02_2016_15h5min.pdf",
          "licence": "none stated", "why_not": "no usable licence is stated"},
         {"source": "IDE-Sisema (SEMAD Minas Gerais) 'Rompimento da barragem Fundão - Contexto socioambiental', 2020, "
                    "information by Fundação Renova", "url": "https://idesisema.meioambiente.mg.gov.br/geonetwork/srv/"
                                                            "api/records/3b02a473-eb88-41a2-9cb7-26fa93767884",
          "licence": "none stated in the record", "why_not": "no usable licence is stated; a 2020 survey of impacted "
                                                              "areas, not the event's extent"}],
     "fetch_failures": ["revistas.ufvjm.edu.br article 191 (Revista Espinhaço): timeout (4 tries)",
                        "ide.vale.ufla.br mirror of 'sisema_barragem_fundao_mariana_area_afetada': timeout"],
     "volume": {"released_m3": 35e6, "source": "Ghahramani et al. 2020, NHESS 20, 3425 (CC BY 4.0): 'about 35 "
                                               "million cubic metres of tailings'",
                "url": "https://doi.org/10.5194/nhess-20-3425-2020"},
     "reason": "no published footprint with a stated usable licence"},
    {"id": "mount_polley_2014", "name": "Mount Polley (Canada)", "dam": "tailings", "date": "2014-08-04",
     "footprint": None,
     "footprint_found": [
         {"source": "BC Chief Inspector of Mines investigation report, Nov 2015",
          "url": "http://mssi.nrs.gov.bc.ca/1_CIMMountPolley/BCMEM-report-3_04-web.pdf", "licence": "none stated",
          "why_not": "no footprint map: off-site mudflow and inundation are stated to be beyond its scope"}],
     "fetch_failures": ["www2.gov.bc.ca PEEIAR summary (2016-06-03; a Golder report for the mine company): empty "
                        "reply (4 tries)", "agupubs.onlinelibrary.wiley.com Petticrew et al. 2015: HTTP 403"],
     "volume": {"released_m3": 25e6, "source": "Ghahramani et al. 2020, NHESS 20, 3425 (CC BY 4.0): 'about 25 million "
                                               "cubic metres of water and tailings'; BC Chief Inspector 2015: 'over 21 "
                                               "million cubic metres'", "url": "https://doi.org/10.5194/nhess-20-3425-2020"},
     "reason": "no published footprint with a usable licence found"},
    {"id": "jagersfontein_2022", "name": "Jagersfontein (South Africa)", "dam": "tailings", "date": "2022-09-11",
     "footprint": None,
     "footprint_found": [
         {"source": "Torres-Cruz & O'Donovan 2023, Scientific Reports 13, 4953, Fig. 5d 'Full extent of the tailings "
                    "runout'", "url": "https://doi.org/10.1038/s41598-023-31633-5", "licence": "CC BY 4.0",
          "why_not": "the runout is shown only as a PlanetScope image (12 Sep 2022) with no delineated outline; "
                     "outlining it would be drawing our own footprint, which the plan forbids"},
         {"source": "NASA Earth Observatory 150497", "url": "https://science.nasa.gov/earth/earth-observatory/"
                                                           "jagersfontein-covered-in-mining-waste-150497",
          "licence": "none stated", "why_not": "Landsat images only, no outline"}],
     "volume": {"released_m3": 5e6, "source": "Torres-Cruz & O'Donovan 2023 (CC BY 4.0): 'between 4 and 6 million m3', "
                                              "agreeing with 5 million m3 from stereo imagery",
                "url": "https://doi.org/10.1038/s41598-023-31633-5"},
     "reason": "no published delineated footprint"},
]
DEVELOPMENT = [("brumadinho_2019", "Brumadinho (Brazil)", "tailings"), ("sardoba_2020", "Sardoba (Uzbekistan)", "water")]
EXCLUDED_FOR_GOOD = ["Kakhovka", "Orsk", "Pajaro", "Al-Tlul", "Gabrielle", "Ussuriysk", "Derna", "Xe-Pian Xe-Namnoy",
                     "Midland / Edenville / Sanford", "Brumadinho", "Sardoba"]


def build():
    rows = []
    for c in CANDIDATES:
        ok = bool(c["footprint"]) and bool(c["volume"])
        rows.append(c | {"qa": "pass" if ok else "excluded", "status": "test" if ok else "excluded",
                         "reason": None if ok else c["reason"]})
    n = sum(r["status"] == "test" for r in rows)
    m = {"type": "embankment_dam_breach", "plan_name": P.NAMES["embankment_dam_breach"], "protocol": "FLOOD_V3_PLAN.md",
         "searched": "2026-12-04", "n_candidates": len(rows), "n_qualifying_events": n,
         "test_events": [r["id"] for r in rows if r["status"] == "test"],
         "development_checks": [{"id": i, "name": nm, "dam": d, "decides_nothing": True,
                                 "footprint": "data/validation/footprints/" + i + ".geojson"} for i, nm, d in DEVELOPMENT],
         "excluded_for_good": EXCLUDED_FOR_GOOD, "records": rows}
    if n < P.MIN_EVENTS:
        m["stop"] = (f"fewer than 2 qualifying events ({n} of {len(rows)} test candidates has both a published footprint "
                     f"with a usable licence and a published released volume)")
    os.makedirs(P.MANIFESTS, exist_ok=True)
    json.dump(m, open(os.path.join(P.MANIFESTS, "embankment_dam_breach.json"), "w"), indent=1, sort_keys=True)
    print(m.get("stop") or f"{n} qualifying events")


if __name__ == "__main__":
    build()
