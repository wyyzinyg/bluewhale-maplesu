package dev.maplesu.manager.hide

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class HideEngineTest {
    @get:Rule
    val temp = TemporaryFolder()

    @Test
    fun capabilitySelectsExpectedLevel() {
        assertEquals(HideLevel.A0, HideLevel.from(RootCapability(false, false, "none")))
        assertEquals(HideLevel.A1, HideLevel.from(RootCapability(true, false, "runtime")))
        assertEquals(HideLevel.A2, HideLevel.from(RootCapability(true, true, "kernel")))
    }

    @Test
    fun sensitivePathsAreAlwaysBlocked() {
        assertTrue(SensitiveGuard.isProtected("/data/adb/modules"))
        assertTrue(SensitiveGuard.isProtected("/data/system/users/0"))
        assertFalse(SensitiveGuard.isProtected("/data/user/0/com.bluefish.ultra/cache/a"))
        assertTrue(SensitiveGuard.isProtected("/data/user/0/com.other.app/files/a"))
    }

    @Test
    fun ledgerOnlyDeletesRegisteredOwnFiles() {
        val root = temp.newFolder("app")
        val ledger = PathLedger(File(root, "ledger.tsv"))
        val own = File(root, "cache/own.log").apply { parentFile?.mkdirs(); writeText("x") }
        val foreign = File(root, "cache/foreign.log").apply { writeText("x") }

        assertTrue(ledger.record(PathEntry(own.absolutePath, "com.bluefish.ultra", PathKind.SELF_LOG, HideLevel.A0)))
        assertFalse(ledger.record(PathEntry(foreign.absolutePath, "com.other.app", PathKind.THIRD_PARTY, HideLevel.A0)))
        assertTrue(ledger.contains(own.absolutePath))

        val engine = DeleteEngine(File(root, "trash"), ledger)
        val plans = engine.preview(listOf(
            PathEntry(own.absolutePath, "com.bluefish.ultra", PathKind.SELF_LOG, HideLevel.A0),
            PathEntry(foreign.absolutePath, "com.other.app", PathKind.THIRD_PARTY, HideLevel.A0),
        ), HideLevel.A0)
        assertTrue(plans[0].allowed)
        assertFalse(plans[1].allowed)
        assertEquals(1, engine.moveToTrash(plans))
        assertFalse(own.exists())
        assertTrue(engine.trashEntries().isNotEmpty())
    }
}
