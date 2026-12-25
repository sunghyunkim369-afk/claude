// 기사 적합성: 행사·홍보·종목 기사는 버리고, 시황·물류·통상 기사는 남겨요 (2026-10 정답 표본 점검에서 찾은 사례)
const test = require("node:test");
const assert = require("node:assert/strict");
const { finalize } = require("../scripts/lib");
const art = (title, extra = {}) => ({ title, desc: "", source: "연합뉴스", tier: 0.9, ...extra });
const topicOf = (title, extra) => { const c = finalize(art(title, extra)); return c ? c.topic : null; };

test("무역 단어가 있어도 공모전·경진대회·상담회·아카데미는 버려요", () => {
  for (const t of ["관세평가분류원, 제27회 품목분류 경진대회 결과 발표", "관세청, 청년 세대와 함께하는 '제7회 탐지견 아카데미 개최'",
    "코트라, 콜롬비아서 FTA 발효 10주년 기념 설명·상담회", "지방기업과 중국 유통망 연결…대구·청주서 소비재 수출상담회",
    "관세청, 2026 관세행정 아이디어 공모전 개최", "울산항만공사, 폐현수막으로 장바구니 제작…상권 활성화 연계도", "[연합뉴스 이 시각 헤드라인] - 18:00"]) {
    assert.equal(topicOf(t), null, t);
  }
});

test("[특징주]·종목 기사는 버려요", () => {
  for (const t of ["[특징주] 사우디-예멘 후티 충돌에 장 초반 해운주 강세", "[美특징주]제너럴밀스, 신규 CEO 지명 소식에도 하락", "[유럽 특징주] BMW CEO \"中 저가차 위협 크지만 관세는 반대\""]) {
    assert.equal(topicOf(t), null, t);
  }
});

test("'지원유세' 안의 '원유'는 유가가 아니에요", () => {
  assert.notEqual(topicOf("보름여 남은 중간선거…트럼프, 주말에도 지원유세로 결집 호소"), "energy");
});

test("기업 금융지원·숙박의 공급망·컨테이너는 무역 이슈가 아니에요", () => {
  assert.notEqual(topicOf("BNK금융그룹, 앵커기업 공급망 활성화 맞춤형 금융지원"), "supply_chain");
  assert.notEqual(topicOf("\"새로운 숙박 모델\"…日 홋카이도서 컨테이너형 호텔 확산"), "shipping");
});

test("정책 간담회·운임·수출 급증 기사는 그대로 남아요", () => {
  assert.equal(topicOf("산업부, 제조업계와 CPTPP 간담회…전기·전자분야 영향 점검"), "agreement");
  assert.equal(topicOf("글로벌 해운 운임 2주 연속 하락…미주 상승에도 유럽·중동 약세"), "shipping");
  assert.equal(topicOf("Ex-India spot rates and surcharges ease as peak comes to an end", { source: "The Loadstar", lang: "en" }), "shipping");
  assert.equal(topicOf("Suez return a major threat to carrier efforts to halt transpac spot rate slide", { source: "The Loadstar", lang: "en" }), "shipping");
  assert.equal(topicOf("China export surge sets up another record annual trade surplus", { source: "SCMP", lang: "en" }), "export_trend");
  assert.equal(topicOf("China charges tech firm with smuggling restricted 'dual-use' optical lenses", { source: "SCMP", lang: "en" }), "export_control");
});
