/- 每个调用独立取得同目录暂存文件。观察点为写完关闭、系统替换完成、保存返回。
   不模拟额外的文件系统失败。单独的目录测试注入拒绝替换和中途写入异常。 -/
namespace Subject
open InvariantSearch

structure Writer where
  phase : Nat := 0
  slot : Nat := 0
  status : Nat := 0
  deriving DecidableEq, Hashable

structure State where
  a : Writer := {}
  b : Writer := {}
  target : Nat := 3
  deriving DecidableEq, Hashable

def advance (w : Writer) (id dst : Nat) : Option (Writer × Nat) :=
  match w.phase with
  | 0 => some (⟨1,id,0⟩,dst)
  | 1 => if w.slot = 0 then some (⟨2,0,2⟩,dst) else some (⟨2,0,1⟩,w.slot)
  | 2 => some ({w with phase := 3},dst)
  | _ => none

def step (s : State) (i : Nat) : Option State :=
  if i = 0 then (advance s.a 1 s.target).map fun (w,d) => {s with a := w, target := d}
  else (advance s.b 2 s.target).map fun (w,d) => {s with b := w, target := d}

def owns (w : Writer) (id : Nat) : Bool :=
  w.slot == (if w.phase == 1 then id else 0) &&
  w.status == (if w.phase >= 2 then 1 else 0)

def violates (s : State) := !(owns s.a 1 && owns s.b 2)
def model : Model State := ⟨{}, ["nextA","nextB"], step, violates⟩
def view (s : State) :=
  [s.a.phase, s.b.phase, s.a.slot + s.b.slot, s.target, s.a.status, s.b.status, (violates s).toNat]

theorem publication (w : Writer) (id dst : Nat) (nz : id ≠ 0)
    (h : owns w id = true) (ready : w.phase = 1) :
    advance w id dst = some (⟨2,0,1⟩,id) := by
  simp [owns,ready] at h
  simp [advance,ready,h.1,nz]

theorem advance_owns (w t : Writer) (id dst d : Nat) (nz : id ≠ 0)
    (h : owns w id = true) (tr : advance w id dst = some (t,d)) : owns t id = true := by
  match hp : w.phase with
  | 0 => simp [advance,hp] at tr; simp [← tr.1,owns]
  | 1 => rw [publication _ _ _ nz h hp] at tr; simp at tr; simp [← tr.1,owns]
  | 2 => simp [advance,hp] at tr; simp [owns,hp] at h; simp [← tr.1,owns,h]
  | n+3 => simp [advance,hp] at tr

theorem isolated (s t : State) (i : Nat) (tr : step s i = some t) :
    if i = 0 then t.b = s.b else t.a = s.a := by
  unfold step at tr
  split at tr <;> simp only [Option.map_eq_some_iff] at tr <;>
    obtain ⟨⟨w,d⟩,_,rfl⟩ := tr <;> simp_all

theorem safe : Safe model := by
  apply inductiveSafety model (fun s => owns s.a 1 = true ∧ owns s.b 2 = true)
  · exact ⟨rfl,rfl⟩
  · intro s t i h tr
    simp only [follow, model] at tr
    split at tr
    · unfold step at tr
      split at tr <;> simp only [Option.map_eq_some_iff] at tr <;>
        obtain ⟨⟨w,d⟩,hw,rfl⟩ := tr
      · exact ⟨advance_owns _ _ _ _ _ (by decide) h.1 hw,h.2⟩
      · exact ⟨h.1,advance_owns _ _ _ _ _ (by decide) h.2 hw⟩
    · contradiction
  · intro s h
    simp [model,violates,h]

#print axioms publication
#print axioms advance_owns
#print axioms isolated
#print axioms safe
end Subject
