/- 对应空间分页淘汰和重建绑定。每份输入持有原始、投影缓冲及可选 SRB。
   释放后仍持有旧包装对象，只查询其有效标志，禁止访问已退役的原生对象。
   对应组件的 Resources.release、_Source.release 和 Bins._release_stages。
   本模型针对 PySide6 6.12.0 在帧外实测的非拥有型 QRhi 包装。 -/
namespace Subject
open InvariantSearch

structure Slot where
  source : Bool := false
  bound : Bool := false
  deriving DecidableEq, Hashable

structure State where
  a : Slot := {}
  b : Slot := {}
  stale : Bool := false
  deriving DecidableEq, Hashable

def bind (p : Slot) : Slot := {p with bound := p.source}
def upload (p : Slot) : Slot := {p with source := true}
def detach (p : Slot) : Slot := {p with bound := false}

def retire (old removed : Bool) := old || removed

def step (s : State) : Nat → Option State
  | 0 => some {s with a := upload s.a}
  | 1 => some {s with b := upload s.b}
  | 2 => if s.a.source then some {s with a := bind s.a} else none
  | 3 => if s.b.source then some {s with b := bind s.b} else none
  | 4 => some ⟨detach s.a,detach s.b,retire s.stale (s.a.bound || s.b.bound)⟩
  | 5 => some {s with a := {}, stale := retire s.stale s.a.source}
  | 6 => some {s with b := {}, stale := retire s.stale s.b.source}
  | 7 => some ⟨{},{},retire s.stale (s.a.source || s.b.source)⟩
  | _ => none

def violates (s : State) := s.stale || (s.a.bound && !s.a.source) || (s.b.bound && !s.b.source)
def model : Model State :=
  ⟨{},["uploadA","uploadB","bindA","bindB","resize","dropA","dropB","release"],step,violates⟩

def view (s : State) :=
  [s.a.source.toNat, s.b.source.toNat, s.a.bound.toNat, s.b.bound.toNat, s.stale.toNat]

theorem keeps_alias (s : State) (h : s.a.source = true) :
    ∃ t, step s 5 = some t ∧ t.stale = true ∧ t.b = s.b := by
  simp [step,retire,h]

theorem retained_on_resize (s t : State) (h : step s 4 = some t) :
    t.a.source = s.a.source ∧ t.b.source = s.b.source := by
  simp [step] at h
  simp [← h,detach]

#print axioms keeps_alias
#print axioms retained_on_resize
end Subject
