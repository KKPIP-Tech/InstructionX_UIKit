/- 分页与源索引。页内坐标过滤前就绑定源行，坏点不能使后续行号前移。
   坐标以 1/8 为离散单位，本文件只证明整数换原点，浮点实现另做回放。 -/
namespace IXSpatial

def page (index capacity : Nat) := index / capacity
def offset (index capacity : Nat) := index % capacity

theorem paging (i cap : Nat) : cap * page i cap + offset i cap = i :=
  Nat.div_add_mod _ _

theorem slot_in_bounds (i cap : Nat) (pos : 0 < cap) : offset i cap < cap :=
  Nat.mod_lt i pos

theorem page_in_bounds (i n cap : Nat) (pos : 0 < cap) (le : i < n) :
    page i cap * cap < n := by
  have same := paging i cap
  rw [Nat.mul_comm] at same
  have h := slot_in_bounds i cap pos
  omega

theorem unique_pair (i j cap : Nat) (p : page i cap = page j cap)
    (o : offset i cap = offset j cap) : i = j := by
  exact (paging i cap).symm.trans (by rw [p,o,paging])

structure Row where
  source : Nat
  coordinate : Int
  invalidPoint : Bool
  invalidChannel : Bool
  deriving DecidableEq

def clean (rows : List Row) := rows.filter fun p => !p.invalidPoint && !p.invalidChannel

theorem exact_rows (rows : List Row) (p : Row) :
    p ∈ clean rows ↔ p ∈ rows ∧ p.invalidPoint = false ∧ p.invalidChannel = false := by
  simp [clean]

theorem order (rows : List Row) :
    ((clean rows).map Row.source).Sublist (rows.map Row.source) := by
  exact List.Sublist.map _ List.filter_sublist

theorem chunks (left right : List Row) :
    clean (left ++ right) = clean left ++ clean right := by simp [clean]

theorem once (rows : List Row) : clean (clean rows) = clean rows := by
  simp [clean,List.filter_filter]

def localX (global origin : Int) := global - origin
def worldX (localValue origin : Int) := localValue + origin

theorem rebase (x origin : Int) : worldX (localX x origin) origin = x := by
  unfold worldX localX
  omega

theorem relative (x y origin : Int) : localX x origin - localX y origin = x - y := by
  unfold localX
  omega

def query : List Nat → Option (List Nat)
  | [0,cap,n,i] =>
    if 0 < cap ∧ i < n then
      let start := cap * page i cap
      some [0,start,offset i cap,min cap (n-start),start + offset i cap]
    else none
  | [1,base,n,mode,bad,channel,origin] =>
    if mode ≤ 1 ∧ 3 ≤ origin then
      let rows := (List.range n).map fun i =>
        let src := if mode = 1 then base + 3*(n-i) else base+i
        let x := Int.ofNat origin + (Int.ofNat i - 3)
        Row.mk src x (i == bad) (i == channel)
      let ok := clean rows
      some ([1,ok.length,n-ok.length] ++ ok.flatMap fun p =>
        [p.source,(worldX (localX p.coordinate origin) origin).toNat])
    else none
  | _ => none

def replay (rows : List (List Nat)) := rows.mapM query

def cases : List (List (List Nat)) :=
  ([1,2,3].map fun pages =>
    let n := pages*65536 + 3
    [0,65535,65536,n-1].map fun i => [0,65536,n,i]) ++
  ([0,1].flatMap fun mode =>
    [0,1,4].map fun n => [0,n,1].eraseDups.map fun bad => [1,37,n,mode,bad,1,8000000])

#print axioms paging
#print axioms slot_in_bounds
#print axioms page_in_bounds
#print axioms unique_pair
#print axioms exact_rows
#print axioms order
#print axioms chunks
#print axioms once
#print axioms rebase
#print axioms relative

end IXSpatial
