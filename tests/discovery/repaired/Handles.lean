/- 退役时把释放交给 QRhi，并立即使自己的 Python 包装失效。
   只建模单设备的已创建资源。Qt 提交和 GPU 帧完成时机另行实窗核对。
   把仍有效的旧包装视为违规。后续动作不能抹去已经发生的错误。 -/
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

def retire (old _removed : Bool) := old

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

theorem retained_on_resize (s t : State) (h : step s 4 = some t) :
    t.a.source = s.a.source ∧ t.b.source = s.b.source ∧
    t.a.bound = false ∧ t.b.bound = false := by
  simp [step] at h
  simp [← h,detach]

theorem isolated (s t : State) (h : step s 5 = some t) :
    t.a = {} ∧ t.b = s.b := by
  simp [step] at h
  simp [← h]

theorem release_twice (s t : State) (h : step s 7 = some t) :
    step t 7 = some t := by
  simp [step] at h
  simp [← h,step,retire]

theorem no_resurrection (s t : State) (i : Nat) (h : step s i = some t) :
    t.stale = s.stale := by
  match i with
  | 0 | 1 | 4 | 5 | 6 | 7 => simp [step] at h; simp [← h,retire]
  | 2 | 3 => simp [step] at h; simp [← h.2]
  | n+8 => simp [step] at h

theorem safe : Safe model := by
  apply inductiveSafety model (fun s => violates s = false)
  · rfl
  · intro s t i h tr
    simp only [follow,model] at tr
    split at tr
    · match i with
      | 0 | 1 | 4 | 5 | 6 | 7 =>
        simp [step] at tr
        simp [violates] at h
        simp [← tr,violates,retire,upload,detach,h] <;> first | exact h.2 | exact h.1.2
      | 2 | 3 =>
        simp [step] at tr
        simp [violates] at h
        simp [← tr.2,violates,bind,h] <;> first | exact h.2 | exact h.1.2
      | n+8 => simp [step] at tr
    · contradiction
  · exact fun _ h => h

#print axioms retained_on_resize
#print axioms isolated
#print axioms release_twice
#print axioms no_resurrection
#print axioms safe
end Subject
