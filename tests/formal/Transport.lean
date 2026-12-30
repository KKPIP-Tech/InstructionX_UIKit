/- 媒体回执按请求域消费，但一份回执可同时携带位置与播放状态。
   每个字段独立保留最高已确认序号，不能用全局最后一条回执屏蔽另一个字段。 -/
namespace IXTransport

structure Field where
  serial : Nat
  value : Nat
  deriving DecidableEq

def patch (old : Field) (k : Nat) (v : Option Nat) : Field :=
  match v with
  | none => old
  | some n => if old.serial < k then ⟨k,n⟩ else old

theorem monotone (old : Field) (k : Nat) (v : Option Nat) :
    old.serial ≤ (patch old k v).serial := by
  cases v <;> simp [patch]
  split <;> (try dsimp) <;> omega

theorem later_wins (old : Field) (k n : Nat) (h : old.serial < k) :
    patch old k (some n) = ⟨k,n⟩ := by simp [patch,h]

theorem repeat_ignored (old : Field) (k : Nat) (v : Option Nat) (h : k ≤ old.serial) :
    patch old k v = old := by cases v <;> simp [patch,Nat.not_lt_of_ge h]

theorem missing_preserves (old : Field) (k : Nat) : patch old k none = old := rfl

theorem different_order (old : Field) (a b : Nat) (x y : Option Nat) (h : a < b) :
    patch (patch old a x) b y = patch (patch old b y) a x := by
  cases x <;> cases y <;> simp [patch]
  all_goals (repeat' split) <;> (try dsimp at *) <;> first | rfl | omega

structure State where
  position : Field := ⟨0,1⟩
  play : Field := ⟨0,1⟩
  seek : Nat := 0
  button : Nat := 0
  sent : Nat := 0
  deriving DecidableEq

def send (s : State) (seek : Bool) :=
  if seek then {s with sent := s.sent+1, seek := s.sent+1}
  else {s with sent := s.sent+1, button := s.sent+1}

def consume (s : State) (k : Nat) : State :=
  {s with button := if s.button = k then 0 else s.button,
          seek := if s.seek = k then 0 else s.seek}

def ack (s : State) (k : Nat) (frame play : Option Nat) (ok : Bool) : State × Bool :=
  if !ok ∨ k = 0 ∨ (k ≠ s.button ∧ k ≠ s.seek) then (s,false)
  else
    let f := patch s.position k frame
    let p := patch s.play k play
    ({consume s k with position := f, play := p},
      decide (s.position.serial < f.serial ∨ s.play.serial < p.serial))

theorem invalid_retry (s : State) (k : Nat) (f p : Option Nat) :
    ack s k f p false = (s,false) := by simp [ack]

theorem stale_rejected (s : State) (k : Nat) (f p : Option Nat)
    (a : k ≠ s.button) (b : k ≠ s.seek) :
    ack s k f p true = (s,false) := by simp [ack,a,b]

theorem cleared (s : State) (k : Nat) (h : 0 < k) :
    k ≠ (consume s k).button ∧ k ≠ (consume s k).seek := by
  simp only [consume]
  constructor <;> split <;> omega

theorem consumed_once (s : State) (k : Nat) (f p x y : Option Nat)
    (h : 0 < k) (pending : k = s.button ∨ k = s.seek) :
    let next := (ack s k f p true).1
    ack next k x y true = (next,false) := by
  have accepted : ¬ (k ≠ s.button ∧ k ≠ s.seek) := by omega
  dsimp only
  apply stale_rejected
  · simpa [ack,accepted,Nat.ne_of_gt h] using (cleared s k h).1
  · simpa [ack,accepted,Nat.ne_of_gt h] using (cleared s k h).2

theorem partial_update (s : State) (k a b : Nat)
    (pending : k = s.seek) (newFrame : s.position.serial < k) (oldPlay : k ≤ s.play.serial) :
    let next := ack s k (some a) (some b) true
    next.2 = true ∧ next.1.position = ⟨k,a⟩ ∧ next.1.play = s.play := by
  have hk : k ≠ 0 := by omega
  unfold ack
  rw [later_wins _ _ _ newFrame, repeat_ignored _ _ _ oldPlay]
  simp [← pending,hk,newFrame]

def output (s : State) (ok : Bool) := [ok.toNat,s.sent,s.position.value,s.play.value]

def walk (s : State) : List (List Nat) → Option (List (List Nat))
  | [] => some []
  | row :: rows => do
    let (t,ok) ← match row with
      | [1,d] => if d < 3 then some (send s (d == 0),true) else none
      | [2,k,f,p] =>
        if 0 < k ∧ k ≤ s.sent ∧ p ≤ 2 ∧ (0 < p ∨ 0 < f) then
          some (ack s k (if f=0 then none else some (f-1))
                        (if p=0 then none else some (p-1)) (f ≤ 100))
        else none
      | [3] => some ({sent := s.sent},true)
      | [4,k] => if 0 < k ∧ k ≤ s.sent then some (s,false) else none
      | _ => none
    return output t ok :: (← walk t rows)

def replay (rows : List (List Nat)) := walk {} rows

def cases : List (List (List Nat)) :=
  [0,1].flatMap fun first =>
    [0,1,2].flatMap fun p =>
      [0,39].flatMap fun f =>
        [0,1].map fun reverse =>
          let seek := [2,if first = 0 then 1 else 2,52,p]
          let pause := [2,if first = 0 then 2 else 1,f,1]
          [[1,if first = 0 then 0 else 2],[1,if first = 0 then 2 else 0]] ++
            (if reverse = 0 then [seek,pause] else [pause,seek]) ++ [pause,seek]

#print axioms monotone
#print axioms later_wins
#print axioms repeat_ignored
#print axioms missing_preserves
#print axioms different_order
#print axioms invalid_retry
#print axioms stale_rejected
#print axioms cleared
#print axioms consumed_once
#print axioms partial_update

end IXTransport
