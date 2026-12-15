#include "effect/app.h"
#include <vector>

#  define WIDE(x) ((x) + 1)
#ifdef NARROW
#define CHECK_EQ(a, b) assert((a) == (b))
#endif

namespace effect::app {

template <typename T>
struct Box {
  std::optional<T> value;
  explicit Box(T v) : value{std::move(v)} {}
  bool operator==(const Box& other) const = default;
};

class Reader final : public Base {
 public:
  int size() const override { return data_->size(); }
  auto items() { return this->data_; }

 private:
  std::vector<int> data_;
};

TEST_F(ReaderTest, reads) {
  auto* reader = dynamic_cast<Reader*>(base.get());
  if (reader == nullptr) {
    throw std::runtime_error("no reader");
  }
  for (auto i = 0; i < reader->size(); ++i) {
    items.push_back(static_cast<int64_t>(i));
  }
  auto add = [&](int a, int b) { return a + b; };
  auto run = [this]() mutable -> Task<int> { co_return co_await fetch(); };
  EXPECT_EQ(reader->size(), add(1, 2));
  while (auto next = reader->next()) {
    switch (next->kind) {
      case Kind::kEnd:
        break;
      default:
        continue;
    }
  }
  try {
    run();
  } catch (const std::exception& e) {
    LOG(ERROR) << e.what();
  }
}

} // namespace effect::app
