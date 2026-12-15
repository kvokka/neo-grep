package app
import java.io.File
class Service(private val log: Logger) : Base() {
    override fun name(): String = "effect"
    suspend fun load(id: Int) { val item = fetch(id) ?: return; item.let { println(it) } }
    companion object { const val LIMIT = 10 }
}
fun main() { val text = "effect"; when (text) { "a" -> one(); else -> two() } }
