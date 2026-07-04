package com.aichat

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Chat
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.core.content.ContextCompat
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.aichat.core.ui.navigation.AiChatNavGraph
import com.aichat.core.ui.navigation.Screen
import com.aichat.core.ui.theme.AiChatTheme
import com.aichat.features.chat.ChatScreen
import com.aichat.features.chatcreate.CreateChatScreen
import com.aichat.features.chats.ChatsScreen
import com.aichat.features.chats.MemoryScreen
import com.aichat.features.profile.ProfileCreateScreen
import com.aichat.features.profile.ProfileScreen
import com.aichat.features.settings.InvariantsScreen
import com.aichat.features.settings.SettingsScreen
import com.aichat.ui.reminders.RemindersScreen
import dagger.hilt.android.AndroidEntryPoint

@AndroidEntryPoint
class MainActivity : ComponentActivity() {

    private val requestPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        requestNotificationPermission()

        setContent {
            AiChatTheme {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = MaterialTheme.colorScheme.background
                ) {
                    AiChatApp()
                }
            }
        }
    }

    private fun requestNotificationPermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (ContextCompat.checkSelfPermission(
                    this, Manifest.permission.POST_NOTIFICATIONS
                ) != PackageManager.PERMISSION_GRANTED
            ) {
                requestPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
    }
}

@Composable
fun AiChatApp() {
    val navController = rememberNavController()
    val navBackStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = navBackStackEntry?.destination?.route

    Scaffold(
        bottomBar = {
            NavigationBar {
                NavigationBarItem(
                    icon = { Icon(Icons.Default.Chat, contentDescription = "Чат") },
                    label = { Text("Чат") },
                    selected = currentRoute == Screen.Chats.route,
                    onClick = {
                        if (currentRoute != Screen.Chats.route) {
                            navController.navigate(Screen.Chats.route) {
                                popUpTo(Screen.Chats.route) { inclusive = true }
                            }
                        }
                    }
                )
                NavigationBarItem(
                    icon = { Icon(Icons.Default.Notifications, contentDescription = "Напоминания") },
                    label = { Text("Напоминания") },
                    selected = currentRoute == Screen.Reminders.route,
                    onClick = {
                        if (currentRoute != Screen.Reminders.route) {
                            navController.navigate(Screen.Reminders.route)
                        }
                    }
                )
            }
        }
    ) { padding ->
        AiChatNavGraph(
            navController = navController,
            modifier = Modifier.padding(padding),
            chatsScreen = {
                ChatsScreen(
                    onChatClick = { chatId ->
                        navController.navigate(Screen.Chat.createRoute(chatId))
                    },
                    onNavigateToCreateChat = {
                        navController.navigate(Screen.CreateChat.route)
                    },
                    onNavigateToSettings = {
                        navController.navigate(Screen.Settings.route)
                    },
                    onNavigateToProfiles = {
                        navController.navigate(Screen.Profiles.route)
                    },
                    onNavigateToCreateProfile = {
                        navController.navigate(Screen.CreateProfile.createRoute(firstLaunch = true)) {
                            popUpTo(0) { inclusive = true }
                        }
                    },
                    onNavigateToMemory = {
                        navController.navigate(Screen.Memory.route)
                    },
                    onNavigateToInvariants = {
                        navController.navigate(Screen.Invariants.route)
                    }
                )
            },
            chatScreen = { chatId ->
                ChatScreen(
                    chatId = chatId,
                    onBack = { navController.popBackStack() }
                )
            },
            createChatScreen = {
                CreateChatScreen(
                    onBack = { navController.popBackStack() },
                    onModelSelected = { chatId ->
                        navController.navigate(Screen.Chat.createRoute(chatId)) {
                            popUpTo(Screen.Chats.route)
                        }
                    }
                )
            },
            settingsScreen = {
                SettingsScreen(
                    onBack = { navController.popBackStack() },
                    onClearHistory = {
                        navController.popBackStack(Screen.Chats.route, inclusive = false)
                    }
                )
            },
            profilesScreen = {
                ProfileScreen(
                    onSelectProfile = {
                        navController.navigate(Screen.Chats.route) {
                            popUpTo(0) { inclusive = true }
                        }
                    },
                    onShowCreateProfile = { navController.navigate(Screen.CreateProfile.createRoute(firstLaunch = false)) },
                    onBack = { navController.popBackStack() }
                )
            },
            memoryScreen = {
                MemoryScreen(
                    onNavigateBack = { navController.popBackStack() }
                )
            },
            invariantsScreen = {
                InvariantsScreen(
                    onNavigateBack = { navController.popBackStack() }
                )
            },
            createProfileScreen = { firstLaunch ->
                ProfileCreateScreen(
                    onProfileCreated = {
                        if (firstLaunch) {
                            navController.navigate(Screen.Chats.route) {
                                popUpTo(0) { inclusive = true }
                            }
                        } else {
                            navController.popBackStack()
                        }
                    },
                    onBack = {
                        if (firstLaunch) {
                            navController.navigate(Screen.Chats.route) {
                                popUpTo(0) { inclusive = true }
                            }
                        } else {
                            navController.popBackStack()
                        }
                    }
                )
            },
            remindersScreen = {
                RemindersScreen()
            }
        )
    }
}