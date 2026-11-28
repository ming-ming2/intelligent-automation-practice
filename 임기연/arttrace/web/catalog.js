export const works = [
  {
    id: "george-iv",
    title: "George IV as Prince of Wales",
    artist: "Gainsborough Dupont",
    date: "1781",
    institution: "National Gallery of Art",
    accession: "1937.1.98",
    credit: "National Gallery of Art · Andrew W. Mellon Collection",
    source: "https://www.nga.gov/artworks/105-george-iv-prince-wales",
    image: "/artworks/george-iv.jpg",
    dimensions: [972, 1200],
    query: {title: "George Prince Wales", artist: "Gainsborough"},
    ledger: ["K-21065 · 장부 6권 130쪽", "K-20891 · 장부 6권 163쪽"],
    note: "미술관 작품 이력에서 재고 번호 13944와 14342를 인용한다. 장부에 적힌 작가명은 T. Gainsborough다.",
  },
  {
    id: "prayer-in-the-mosque",
    title: "Prayer in the Mosque",
    artist: "Jean-Léon Gérôme",
    date: "1874년 이전 또는 당년",
    institution: "The Metropolitan Museum of Art",
    accession: "87.15.130",
    credit: "The Metropolitan Museum of Art · Catharine Lorillard Wolfe Collection",
    source: "https://www.metmuseum.org/art/collection/search/436482",
    image: "/artworks/prayer-in-the-mosque.jpg",
    dimensions: [1015, 1200],
    query: {title: "Prière dans la Mosquée", artist: "Jean-Léon Gérôme"},
    ledger: ["K-20643 · 장부 2권 76쪽"],
    note: "장부의 프랑스어 제목은 Prière dans la Mosquée다. 미술관과 장부에 같은 소장번호가 기록되어 있다.",
  },
];

export const lookupWork = (id) => works.find((work) => work.id === id);

export function illustratedWork({institution, accession}) {
  return works.find(work => work.accession === accession &&
    work.institution.replace(/^The /, "") === institution);
}
