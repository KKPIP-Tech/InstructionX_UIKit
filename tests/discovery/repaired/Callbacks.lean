/- 仅建模两个独立快捷键和一个一次性监听。刷新过程不允许嵌套安装。
   外层根据最新的启用项更新绑定。原有多余绑定不会被模型凭空删除。
   操作返回后对比注册状态、管理器持有情况和宿主真实有效项数量。 -/
namespace Subject
open InvariantSearch

structure Key where
  enabled : Bool := true
  owned : Bool := true
  live : Nat := 1
  deriving DecidableEq, Hashable

def Key.ok (k : Key) := (k.enabled == k.owned && k.live == k.enabled.toNat)
def Key.drop (k : Key) : Key := {k with owned := false, live := k.live - k.owned.toNat}
def Key.install (k : Key) : Key :=
  if k.enabled then {k with owned := true, live := k.live + 1} else k

structure State where
  a : Key := {}
  b : Key := {}
  listener : Nat := 0
  deriving DecidableEq, Hashable

-- 一次性添加回调有 AA、AB、BA、BB 四种，前者指定触发者，后者指定禁用目标。
def notify (s : State) : State :=
  if (s.a.enabled && s.listener == 1) || (s.b.enabled && s.listener == 3) then
    {s with a.enabled := false, listener := 0}
  else if (s.a.enabled && s.listener == 2) || (s.b.enabled && s.listener == 4) then
    {s with b.enabled := false, listener := 0}
  else s

def refresh (s : State) : State :=
  let t := notify {s with a := s.a.drop, b := s.b.drop}
  {t with a := t.a.install, b := t.b.install}

def step (s : State) : Nat → Option State
  | 0 => some (refresh s)
  | 1 => some (refresh {s with a.enabled := !s.a.enabled})
  | 2 => some (refresh {s with b.enabled := !s.b.enabled})
  | 3 => some {s with listener := 0}
  | k+4 => if k < 4 then some {s with listener := k+1} else none

def violates (s : State) := !(s.a.ok && s.b.ok)

def model : Model State :=
  ⟨{},["refresh","toggleA","toggleB","cancel","AA","AB","BA","BB"],step,violates⟩

-- 仅用于观察。隐藏宿主的监听器时，保持转移函数和安全定理完全相同。
def includeListener := true

def view (s : State) :=
  [s.a.enabled.toNat, s.b.enabled.toNat, s.a.owned.toNat, s.b.owned.toNat,
   s.a.live, s.b.live] ++ (if includeListener then [s.listener] else [])

theorem after_close (k : Key) (h : k.ok = true) : k.drop.live = 0 := by
  simp [Key.ok] at h
  simp [Key.drop,h]

theorem installed (k : Key) (h : k.owned = false) (l : k.live = 0) :
    k.install.ok = true := by
  cases e : k.enabled <;> simp [Key.ok,Key.install,e,h,l]

def clean (s : State) := s.a.owned = false ∧ s.a.live = 0 ∧ s.b.owned = false ∧ s.b.live = 0

theorem notify_clean (s : State) (h : clean s) : clean (notify s) := by
  unfold notify
  split
  · exact h
  split <;> exact h

theorem after_refresh (s : State)
    (a : s.a.live = s.a.owned.toNat) (b : s.b.live = s.b.owned.toNat) :
    violates (refresh s) = false := by
  let t := {s with a := s.a.drop, b := s.b.drop}
  have c : clean t := by simp [t,clean,Key.drop,a,b]
  obtain ⟨ao,al,bo,bl⟩ := notify_clean t c
  change (!((notify t).a.install.ok && (notify t).b.install.ok)) = false
  rw [installed _ ao al, installed _ bo bl]
  rfl

theorem safe : Safe model := by
  apply inductiveSafety model (fun s => violates s = false)
  · rfl
  · intro s t i h tr
    have live := h
    simp [violates, Key.ok] at live
    have a : s.a.live = s.a.owned.toNat := by rw [live.1.2,live.1.1]
    have b : s.b.live = s.b.owned.toNat := by rw [live.2.2,live.2.1]
    simp only [follow,model] at tr
    split at tr
    · match i with
      | 0 | 1 | 2 =>
        simp [step] at tr
        subst t
        exact after_refresh _ a b
      | 3 =>
        simp [step] at tr
        subst t
        exact h
      | k+4 =>
        simp only [step] at tr
        split at tr
        · cases tr; exact h
        · contradiction
    · contradiction
  · exact fun _ h => h

#print axioms after_close
#print axioms installed
#print axioms notify_clean
#print axioms after_refresh
#print axioms safe
end Subject
